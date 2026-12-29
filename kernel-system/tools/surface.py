#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""An explicit, inspectable kernel-regression model for workload transfer."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import hashlib
import re
import numpy as np

from provenance import ROOT, load_gz, digest, canon
from run import cases, validate
from guest_boot import boot

BASE = ("m01", "m02", "m03", "m04")


def read(path):
    return json.loads(Path(path).read_text())


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n"
    if path.exists() and path.read_text() != data:
        raise ValueError(f"refuse to overwrite a different record: {path}")
    if not path.exists():
        path.write_text(data)


def tag(value):
    return hashlib.sha256(canon(value)).hexdigest()


def trial(root, build, folder, mode="measure", require_full=True):
    directory = root / "logs" / folder
    t = read(directory / "trial.json")
    meta = read(root / "builds" / build / "build.json")
    if t["mode"] != mode or meta["image"] != t["image"] or digest(
            root / "builds" / build / meta.get("boot_file","bzImage")) != meta["image"]:
        raise ValueError("wrong binary or run mode " + folder)
    for f, h in t["artifacts"].items():
        if Path(f).name != f or digest(directory / f) != h:
            raise ValueError("artifact mismatch " + f)
    if mode in ("measure", "profile") and t["cpus"] != 1:
        raise ValueError("single vCPU required")
    names = list(t.get("cases", {}))
    expected = (["noop","netprobe","hostprobe","fullprobe"] if t.get("suite")=="exporter"
                else [r["id"] for r in cases()])
    if t.get("suite")=="postgres":
        from pguser import JOBS
        expected=["noop",*JOBS]
    if t.get("suite")=="applications":
        from appuser import JOBS
        expected = ["noop",*JOBS]
    if t.get("suite") in ("hardware","bringup"):
        from deviceuser import JOBS
        expected=["noop",*JOBS] if t["suite"]=="hardware" else ["noop"]
    if mode != "kunit" and require_full and names != expected:
        raise ValueError("incomplete panel")
    check = validate((directory / "serial.txt").read_text(errors="replace"), names, mode, directory)
    if not all(t[k] == v for k, v in check.items()):
        raise ValueError("trial metadata disagree with raw results " + folder)
    runtime = {"coverage": "coverage-runtime.json", "audit": "audit-runtime.json"}.get(
        mode, "runtime.json")
    if t.get("suite")=="exporter":
        runtime = "exporter-runtime.json"
    if t.get("suite")=="postgres":
        runtime = "postgres-runtime.json"
    if t.get("suite")=="applications":
        runtime = "applications-runtime.json"
    if t.get("suite") in ("hardware","bringup"):
        runtime="hardware-runtime.json"
    if t.get("suite") in ("applications","exporter","postgres") and mode=="coverage":
        runtime=t["suite"]+"-coverage-runtime.json"
    if meta.get("arch","x86_64") != t.get("arch","x86_64"):
        raise ValueError("architecture mismatch")
    if meta.get("arch") == "arm64":
        runtime = "arm-" + runtime
    if meta.get("arch") == "riscv64":
        runtime = "rv-" + runtime
    if mode != "kunit" and t["runtime"] != read(root / "config" / runtime):
        raise ValueError("guest image changed")
    if (mode == "audit" and t["cpus"] != 2) or (mode == "coverage" and t["cpus"] != 1):
        raise ValueError("unexpected CPU count")
    return t


def compare_runtime(one, other, partial=False):
    for key in ("firmware", "qemu_sha256", "runtime"):
        if one[key] != other[key]:
            raise ValueError("different guest environment " + key)
    if not partial and one["checks"].keys() != other["checks"].keys():
        raise ValueError("different check sets")
    for name, value in other["checks"].items():
        if one["checks"].get(name) != value:
            raise ValueError("behavior mismatch " + name)


def amount(t, names, field="kernel"):
    return np.asarray([t["cases"][n][field] for n in names], dtype=np.float64)


def rfloat(v):
    return round(float(v), 9)


class Surface:
    """A prior covariance derived from baseline execution fields and patch anchors."""
    def __init__(self, root=ROOT, reference="base"):
        self.root = root
        self.reference = reference
        self.image = "Image" if reference.startswith("arm") or reference=="rvbase" else "bzImage"
        self.rows = [c for c in cases() if c["split"] != "control"]
        self.ids = [r["id"] for r in self.rows]
        self.train = np.array([i for i, r in enumerate(self.rows) if r["split"] == "train"])
        self.test = np.array([i for i, r in enumerate(self.rows) if r["split"] == "holdout"])
        self.actions = read(root / "config/actions.json")
        self.baseline = [trial(root,reference,reference+"/" + m) for m in BASE]
        for other in self.baseline[1:]:
            compare_runtime(self.baseline[0], other)
        k = np.array([amount(t, self.ids) for t in self.baseline])
        self.base = np.median(k, axis=0)
        ns = np.array([amount(t, self.ids, "user") for t in self.baseline])
        self.cost = self.base + np.median(ns, axis=0)
        self.cost /= np.median(self.cost)
        # Robust empirical noise floor in percentage points. This is a heuristic,
        # never presented as a confidence guarantee.
        self.noise = np.maximum(.20, 1.4826 * np.median(
            np.abs(100 * (k / self.base - 1)), axis=0))
        base_profile = trial(root, reference, reference + "/profile", "profile")
        compare_runtime(self.baseline[0], base_profile)
        self.fields = load_gz(root / "results" / reference / "fields.json.gz")["counts"]
        self.names = sorted(set().union(*(self.fields[n].keys() for n in self.ids)))
        self.hits = np.asarray([[self.fields[n].get(f, 0) for f in self.names] for n in self.ids],
                               dtype=np.float64)
        w = np.sqrt(self.hits / self.hits.sum(axis=1, keepdims=True))
        self.sim = w @ w.T
        self.input_hash = tag(dict(names=self.ids, base=[tag(t) for t in self.baseline],
                                   fields=digest(root / "results" / reference / "fields.json.gz"),
                                   cases=digest(ROOT / "guest/cases.tsv")))

    def exposure(self, action):
        a = self.actions[action]
        features = []
        for group in a["features"]:
            if group == ["@all"]:
                pressure = np.ones(len(self.ids))
            elif group and group[0].startswith("@path:"):
                loc = load_gz(self.root / "results" / self.reference / "fields.json.gz")["loc"]
                names = [f for f in self.names if loc.get(f, [""])[0].startswith(group[0][6:])]
                pressure = self.hits[:, [self.names.index(n) for n in names]].sum(1) / self.base
            else:
                pressure = self.hits[:, [self.names.index(n) for n in group]].sum(1) / self.base
            norm = np.max(pressure[self.train])
            if not norm:
                raise ValueError("no calibration evidence for " + str(group))
            features.append(pressure / norm)
        return np.stack(features, axis=1) / np.sqrt(len(features))

    def prior(self, actions):
        x = np.column_stack([self.exposure(a) for a in actions])
        k = (x @ x.T) * (0.90 + 0.10 * self.sim) * 100.0
        return k

    def design(self, action, budget=4):
        k = self.prior([action])
        selected = []
        options = set(self.train.tolist())
        initial = np.trace(k)
        for _ in range(budget):
            expected = (k ** 2).sum(0) / (k.diagonal() + 2 * self.noise ** 2)
            score = expected / self.cost
            best = max(sorted(options), key=lambda j: score[j])
            if expected[best] < initial * 1e-5:
                break
            options.remove(best)
            denom = k[best, best] + 2 * self.noise[best] ** 2
            k -= np.outer(k[:, best], k[best, :]) / denom
            selected.append(dict(case=self.ids[best], reduction=rfloat(expected[best]),
                                 cost=rfloat(self.cost[best]),
                                 remaining_proxy=rfloat(np.trace(k) / initial)))
        return dict(action=action, spec=self.actions[action], input_hash=self.input_hash,
                    selected=selected, initial_proxy=rfloat(initial), budget=budget)

    def fit(self, actions, inds, values, repeats=1, prior=None):
        # Conditional Gaussian mean. A maps already measured percent changes
        # to the posterior mean for every workload, including unexecuted jobs.
        k = self.prior(actions)
        idx = np.asarray(inds, dtype=int)
        if len(idx) != len(set(idx.tolist())) or len(idx) != len(values):
            raise ValueError("label shape or duplicate")
        p = np.zeros(len(k)) if prior is None else np.asarray(prior)
        noise2 = self.noise[idx] ** 2 * (1 / repeats + 1 / len(self.baseline)) + .1 ** 2
        train = k[np.ix_(idx, idx)] + np.diag(noise2)
        A = np.linalg.solve(train, k[idx]).T
        values = np.asarray(values)
        predictions = p + A @ (values - p[idx])
        uncertainty = np.maximum(0., k.diagonal() - (A * k[:, idx]).sum(1))
        result = {}
        for i, n in enumerate(self.ids):
            donors = sorted([(j, weight) for j, weight in zip(idx, A[i]) if abs(weight) > .0001],
                            key=lambda pair: -abs(pair[1]))
            status = ("observed" if i in idx else "no exposure" if k[i, i] < 1e-10 else
                      "abstain" if uncertainty[i] > .5 * k[i, i] else "transfer")
            result[n] = dict(predicted_pp=rfloat(predictions[i]),
                             spread_proxy_pp=rfloat(np.sqrt(uncertainty[i] + self.noise[i] ** 2)),
                             status=status,
                             donors=[[self.ids[j], rfloat(v)] for j, v in donors[:5]])
        return dict(actions=actions, input_hash=self.input_hash, cases=result,
                    targets=[self.ids[i] for i in idx], labels=[rfloat(v) for v in values],
                    order=self.ids, A=np.round(A, 12).tolist())

    def probe(self, action, runtime, budget=4, prior=None):
        plan = self.design(action, budget)
        meta = read(self.root / "builds" / action / "build.json")
        plan["image"] = meta["image"]
        plan["patch"] = digest(self.root / plan["spec"].get("recipe", "patches/" + action + ".patch"))
        save(self.root / "models" / action / "plan.json", plan)
        order = [r["case"] for r in plan["selected"]]
        if not order:
            raise ValueError("no informative test")
        print(action, "selected", order, flush=True)
        def execute(build, folder):
            dest = self.root / "logs" / action / folder
            if not (dest / "trial.json").exists():
                boot(self.root / "builds" / build / self.image, runtime, dest, "measure",
                     ",".join(["noop"] + order))
            return trial(self.root, build, action + "/" + folder, require_full=False)
        with ThreadPoolExecutor(2) as pool:
            b, c = [f.result() for f in (pool.submit(execute, self.reference, "probe-base"),
                                         pool.submit(execute, action, "probe-change"))]
        compare_runtime(b, c)
        compare_runtime(self.baseline[0], b, partial=True)
        y = 100 * (1 - amount(c, order) / amount(b, order))
        out = self.fit([action], [self.ids.index(n) for n in order], y,prior=prior)
        if prior is not None:
            out["prior"] = [rfloat(v) for v in prior]
        out.update(plan_hash=tag(plan), calibration_hashes=[tag(b), tag(c)])
        save(self.root / "models" / action / "early.json", out)
        print("locked", action, [(k, round(v, 3)) for k, v in zip(order, y)], flush=True)
        return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("action")
    ap.add_argument("runtime", type=Path)
    ap.add_argument("--budget", type=int, default=4)
    args = ap.parse_args()
    Surface().probe(args.action, args.runtime, args.budget)
