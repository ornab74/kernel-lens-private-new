#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Select disjoint patches using the training gate, then lock a compound prediction."""
from pathlib import Path
import json
import argparse
import numpy as np
from surface import ROOT, Surface, read, save, tag, rfloat, digest, load_gz


def combine(s, key, candidates, title, pairs=9):
    root = s.root
    if pairs < 7 or not candidates or len(set(candidates)) != len(candidates):
        raise ValueError("need unique candidates and at least seven pairs")
    decisions = {n:read(root / "models" / n / "screen.json") for n in candidates}
    members = [n for n,item in decisions.items() if item["gate"]]
    if not members or any(decisions[n]["review"] for n in members):
        raise ValueError("review selections before composing the stack")
    parts = [s.actions[n] for n in members]
    files = [f for part in parts for f in part["files"]]
    if len(files) != len(set(files)):
        raise ValueError("do not concatenate overlapping patches")
    patch = "".join((root / "patches" / (n + ".patch")).read_text()
                    for n in members if s.actions[n]["files"])
    dest = root / "patches" / (key + ".patch")
    if dest.exists() and dest.read_text() != patch:
        raise ValueError("locked patch differs")
    if not dest.exists():
        dest.write_text(patch)
    spec = dict(title=title, group="Combination", files=sorted(files), members=members,
                candidates=candidates, pairs=pairs,
                features=[e for part in parts for e in part["features"]],
                primary=list(dict.fromkeys(x for part in parts for x in part["primary"])),
                description="Combined " + ", ".join(p["title"].lower() for p in parts) +
                            ". The 25 training workloads determined which changes qualified.",
                contract="All workload checks and KUnit results must match the original. "
                         "Repeat comparisons on fresh guest pairs and review higher event counts.")
    if key in s.actions and spec != s.actions[key]:
        raise ValueError("existing action differs")
    if key not in s.actions:
        s.actions[key] = spec
        (root / "config/actions.json").write_text(json.dumps(s.actions, indent=2) + "\n")
    return spec


def interactions(s, first, second, previous):
    """Train a call-flow adjustment on training-only traces. No candidate holdout traces."""
    u, v = s.exposure(first), s.exposure(second)
    path = s.root / "results" / first / "fields.json.gz"
    traced = load_gz(path)["counts"]
    delta = []
    for group in s.actions[second]["features"]:
        raw = np.array([sum(s.fields[n].get(f,0) for f in group) for n in s.ids]) / s.base
        after = np.array([sum(traced[s.ids[i]].get(f,0) for f in group)
                          for i in s.train]) / s.base[s.train]
        delta.append((after - raw[s.train]) / raw[s.train].max())
    labels = np.stack(delta, axis=1) / np.sqrt(len(delta))
    z = u[s.train]
    coef = np.linalg.solve(z.T @ z + np.eye(z.shape[1]) * .001, z.T @ labels)
    x = np.maximum(0, v + u @ coef)
    # Query the same donor model at the predicted call rates.
    K = s.prior([second])
    noise = s.noise[s.train] ** 2 * (1 / len(previous["measurement_hashes"])
                                  + 1 / len(s.baseline)) + .1 ** 2
    cross = (x @ v[s.train].T) * (0.9 + 0.1 * s.sim[:,s.train]) * 100
    A = np.linalg.solve(K[np.ix_(s.train,s.train)] + np.diag(noise), cross.T).T
    return dict(upstream=first, downstream=second, train_trace=digest(path),
                coefficients=np.round(coef, 12).tolist(), A=np.round(A,12).tolist(),
                order=s.ids, targets=[s.ids[i] for i in s.train])


def forecast(s, key):
    root = s.root
    spec = s.actions[key]
    models = {n:read(root / "models" / n / "training.json") for n in spec["members"]}
    decisions = {n:read(root / "models" / n / "screen.json") for n in spec["candidates"]}
    for n,m in models.items():
        if (not decisions[n]["gate"] or tag(m) != decisions[n]["model_hash"] or
                m["targets"] != [s.ids[i] for i in s.train] or m["input_hash"] != s.input_hash
                or m["actions"] != [n]):
            raise ValueError("invalid or out-of-split model " + n)
    if [n for n,v in decisions.items() if v["gate"]] != spec["members"]:
        raise ValueError("members disagree with training decisions")
    adjunct = {}
    if "mib" in models and "digits" in models:
        adjunct["digits"] = interactions(s, "mib", "digits", models["digits"])
    cases = {}
    for i,name in enumerate(s.ids):
        additions = {}
        donors = []
        raw = 0
        for n,m in models.items():
            w = np.array(adjunct.get(n, m)["A"][i])
            y = np.array(m["labels"])
            additions[n] = rfloat(w @ y)
            raw += m["cases"][name]["predicted_pp"]
            donors.extend([[n + " / " + m["targets"][j], rfloat(weight)]
                           for j, weight in enumerate(w) if abs(weight) > .0001])
        donors.sort(key=lambda t:-abs(t[1]))
        cases[name] = dict(predicted_pp=rfloat(sum(additions.values())), parts=additions,
                           additive_pp=rfloat(raw), donors=donors[:5],
                           status="transfer" if donors else "no exposure")
    return dict(action=key, spec=spec, cases=cases, interactions=adjunct,
                order=s.ids, input_hash=s.input_hash, targets=[],
                models={n:tag(m) for n,m in models.items()},
                screens={n:tag(v) for n,v in decisions.items()},
                patch=digest(root / "patches" / (key+".patch")),
                description="Sum donor forecasts. Update decimal call exposure from network "
                            "training traces using a ridge fit before applying the donor weights.")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("key")
    p.add_argument("candidates", nargs="+")
    p.add_argument("--title", default="Selected source changes")
    p.add_argument("--pairs", type=int, default=9)
    args = p.parse_args()
    s = Surface()
    plan = combine(s, args.key, args.candidates, args.title, args.pairs)
    f = forecast(s,args.key)
    save(ROOT / "models" / args.key / "forecast.json", f)
    print(plan["members"], tag(f), flush=True)
    for k,v in f["cases"].items():
        if abs(v["predicted_pp"]) > .50:
            print(k, v["predicted_pp"], "additive", v["additive_pp"], flush=True)
