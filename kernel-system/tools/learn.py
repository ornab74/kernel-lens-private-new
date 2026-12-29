#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Score locked predictions, assimilate the measurements, and extend the build ledger."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import tempfile
import numpy as np

from surface import (Surface, BASE, ROOT, trial, compare_runtime, amount,
                     save, read, rfloat, tag, digest, load_gz, canon)
from fields import fields
from run import cases
from provenance import reference_build,config_name


def identity(root, key):
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", key):
        raise ValueError("invalid build key")
    build = root / "builds" / key
    m = read(build / "build.json")
    if digest(build / m.get("boot_file","bzImage")) != m["image"]:
        raise ValueError("binary changed")
    config = config_name(key)
    if digest(root / "config" / config) != m["config"]:
        raise ValueError("wrong config")
    for file, h in m["modules"].items():
        if digest(build / "modules" / file) != h["sha256"]:
            raise ValueError("module changed")
    idx = load_gz(build / "index.json.gz")
    if tag(idx) != m["index_hash"] or len(idx["symbols"]) != m["functions"]:
        raise ValueError("index changed")
    release = load_gz(root / "config/release.json.gz")
    if release["sha256"] != m["release_sha"]:
        raise ValueError("wrong source archive")
    pins = idx["sources"]
    for p, sha in pins.items():
        if p in m["delta"]:
            if m["delta"][p] != sha or digest(build / "source" / p) != sha:
                raise ValueError("modified source version " + p)
        elif release["files"][p][1] != sha:
            raise ValueError("wrong upstream source version " + p)
    if any(r[1] and r[1] not in pins for r in idx["symbols"]):
        raise ValueError("unpinned mapping")
    return m


def units(root, key):
    unit = trial(root, key, key + "/kunit", "kunit")
    log = (root / "logs" / key / "kunit/serial.txt").read_text()
    suites = re.findall(r"^\[[^]]+\] ok \d+ (\S+)", log, re.M)
    refkey = reference_build(key) if key not in ("plainbase","plainopt") else "base"
    if key != refkey:
        ref = read(root / "logs" / refkey / "kunit/trial.json")
        if (Counter(unit["passed"]) != Counter(ref["passed"])
                or Counter(unit["skipped"]) != Counter(ref["skipped"])):
            raise ValueError("KUnit test set changed")
    if (len(suites) != 13 if refkey == "base" else len(suites)<10):
        raise ValueError("incomplete suite results")
    return dict(suites=suites, leaves_passed=len(unit["passed"]) - len(unit["suites"]),
                skipped=unit["skipped"], evidence=tag(unit))


def signed_delta(old, new):
    return 100.0 * (1.0 - np.array(new) / np.array(old))


def score(s, pred, actual):
    test = s.test
    expected = np.array([pred["cases"][s.ids[i]]["predicted_pp"] for i in test])
    y = actual[test]
    delta = np.abs(expected - y)
    return dict(n=len(test), mae_pp=rfloat(np.mean(delta)),
                zero_mae_pp=rfloat(np.mean(np.abs(y))), max_error_pp=rfloat(np.max(delta)),
                forecasts={s.ids[i]:dict(predicted_pp=rfloat(est),actual_pp=rfloat(actual[i]))
                           for i, est in zip(test, expected)})


def summary(s, key, runs, base=None, paired=False):
    if base is None:
        base = s.baseline
    for m in [*base, *runs]:
        compare_runtime(s.baseline[0], m)
    def data(rows, field="kernel"):
        return np.vstack([amount(t, s.ids, field) for t in rows])
    x, y = data(base), data(runs)
    centers = np.median(x, axis=0), np.median(y, axis=0)
    raw = signed_delta(x, y) if paired else signed_delta(centers[0], y)
    changes = np.median(raw, axis=0) if paired else signed_delta(*centers)
    old_u, new_u = data(base, "user"), data(runs, "user")
    def aggregate(indices, with_user=False):
        b, c = (x + old_u, y + new_u) if with_user else (x, y)
        totals = [v[:,indices].sum(axis=1) for v in (b, c)]
        medians = [np.median(v[:,indices], axis=0).sum() for v in (b, c)]
        perc = signed_delta(*totals) if paired else signed_delta(medians[0], totals[1])
        delta = np.median(perc) if paired else signed_delta(*medians)
        return dict(change_pp=rfloat(delta), before=rfloat(medians[0]), after=rfloat(medians[1]),
                    runs=[rfloat(x) for x in perc], min_pp=rfloat(np.min(perc)), max_pp=rfloat(np.max(perc)))
    workloads = {}
    groups = sorted({r["group"] for r in s.rows})
    for i,n in enumerate(s.ids):
        row = dict(change_pp=rfloat(changes[i]), before=rfloat(centers[0][i]), after=rfloat(centers[1][i]),
                   base=[int(v) for v in x[:,i]], candidate=[int(v) for v in y[:,i]],
                   runs=[rfloat(v) for v in raw[:,i]], min_pp=rfloat(np.min(raw[:,i])),
                   max_pp=rfloat(np.max(raw[:,i])), noise_pp=rfloat(s.noise[i]),
                   lower_count=int(np.sum(raw[:,i] > 0)))
        workloads[n] = row
    group_stats = {g:aggregate([j for j,r in enumerate(s.rows) if r["group"] == g]) for g in groups}
    broad = [j for j,r in enumerate(s.rows) if r["group"] not in ("monitor", "utilities")]
    stats = dict(build=key, paired=paired, repeats=len(runs), baselines=len(base),
                 all=aggregate(slice(None)), kernel_plus_user=aggregate(slice(None), True),
                 train=aggregate(s.train), holdout=aggregate(s.test), non_monitor=aggregate(broad),
                 groups=group_stats, workloads=workloads,
                 review=[s.ids[i] for i, change in enumerate(changes) if change < -2],
                 baseline_ids=[tag(t) for t in base], trial_ids=[tag(t) for t in runs])
    return stats, changes


def check_profile(root, key):
    dest, logs = root / "results" / key, root / "logs" / key / "profile"
    profile = trial(root, key, key + "/profile", "profile")
    parent = reference_build(key)
    compare_runtime(read(root / "logs" / parent / "m01/trial.json"), profile)
    with tempfile.TemporaryDirectory() as tmp:
        fields(root / "builds" / key, logs, Path(tmp))
        for f in ("fields.json.gz", "coverage.json", "hot.csv"):
            if digest(Path(tmp) / f) != digest(dest / f):
                raise ValueError("profile derivation mismatch: " + f)
    return dict(profile=tag(profile), fields=digest(dest / "fields.json.gz"),
                coverage=digest(dest / "coverage.json"))


def ledger(root):
    path = root / "models/ledger.jsonl"
    entries = [json.loads(l) for l in path.read_text().splitlines()] if path.exists() else []
    prior = None
    keys = set()
    # Several builds include the very same hard-linked module. Reuse a digest
    # only within this pass and only for the same unchanged filesystem object.
    checked = {}
    def fingerprint(target):
        def identity_stamp():
            s = target.stat()
            return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns
        before = identity_stamp()
        if before not in checked:
            value = digest(target)
            if before != identity_stamp():
                raise ValueError("evidence changed while reading " + str(target))
            checked[before] = value
        return checked[before]
    for i, e in enumerate(entries):
        if (e["previous"] != prior or e["number"] != i or e["build"] in keys or
                e["hash"] != tag({k:v for k,v in e.items() if k != "hash"})):
            raise ValueError("ledger chain broken at entry " + str(i))
        for path, sha in e["files"].items():
            if Path(path).is_absolute() or ".." in Path(path).parts or fingerprint(root / path) != sha:
                raise ValueError("altered evidence " + path)
        prior = e["hash"]
        keys.add(e["build"])
    return entries


def append(root, key, data):
    records = ledger(root)
    if key != "base" and (not records or records[0]["build"] != "base"):
        raise ValueError("record baseline first")
    prior = next((e for e in records if e["build"] == key), None)
    files = {}
    for folder in ("builds", "results", "logs", "models"):
        base = root / folder / key
        if base.exists():
            for p in sorted(base.rglob("*")):
                if p.is_file() and p.suffix != ".raw":
                    files[p.relative_to(root).as_posix()] = digest(p)
    for p in (root / "patches" / (key + ".patch"), root / "logs" / (key + "-build.log"),
              root / "config/protocol.json", root / "config/release.json.gz",
              root / "config/linux.config", root / "guest/cases.tsv"):
        if p.exists():
            files[p.relative_to(root).as_posix()] = digest(p)
    extras = []
    plan=root/"models/line-transfer/plan.json"
    if plan.is_file() and key in read(plan)["evaluation"]:
        # Only this registered sequence promises prospective line forecasts.
        # The score and the later refit must stay outside this entry.
        from line_transfer import HOME, POLICY, PROGRAMS, rule
        loc=HOME/key/"forecast.json"
        forecast=read(root/loc)
        expected=prior["previous"] if prior else records[-1]["hash"]
        settings=read(root/POLICY)
        if (forecast["prior"]!=expected or forecast["image"]!=data["image"] or
                forecast["mode"]!="before registration" or forecast["build"]!=key or
                forecast["policy"]!=tag(settings) or settings!=rule(root,read(plan))):
            raise ValueError("missing or stale entry-line forecast for "+key)
        if not prior and (root/HOME/key/"scored.json").exists():
            raise ValueError("unexpected early labels for "+key)
        extras.extend([str(loc),str(POLICY),str(plan.relative_to(root)),*PROGRAMS])
    first=root/"models/first-lines/protocol.json"
    if first.is_file() and key in read(first)["forecasts"]:
        from first_lines import ready as first_ready,RECORD as first_record
        history=records[:prior["number"]] if prior else records
        if not prior and (root/first_record/(key+".json")).exists():
            raise ValueError("unexpected first-appearance labels before registration")
        extras.extend(first_ready(root,key,history,data["image"]))
        if key=="rvbase" and (root/"models/entry-confidence/plan.json").is_file():
            from entry_confidence import ready as confidence_ready
            extras.extend(confidence_ready(root,history,data["image"]))
    preview="models/"+key+"/before-lines.json"
    if preview in files:
        before=read(root/preview)
        if (before["prior"]!=(prior["previous"] if prior else records[-1]["hash"])
                or before["image"]!=data["image"] or before["build"]!=key):
            raise ValueError("independent forecast belongs to a different history or image")
        from line_transfer import PROGRAMS as line_code,POLICY as line_settings,PLAN as line_plan
        extras+=["tools/next_lines.py",str(line_plan),str(line_settings),*line_code]
    if key=="fieldmix":
        from mix_study import FORECAST,PLAN,PROGRAMS,SPEC,BOUNDARY
        if preview not in files or read(root/FORECAST)["selection"]!=tag(read(root/PLAN)):
            raise ValueError("missing fieldmix forecasts")
        extras+=[*PROGRAMS,str(SPEC),str(PLAN),str(BOUNDARY),str(FORECAST)]
    if key=="reportpair" and (root/"models/formatter-transfer/policy.json").is_file():
        from formatter_transfer import LOCK, PRIOR, POLICY, SCRIPTS
        if read(root/LOCK)["design"]!=tag(read(root/PRIOR)):
            raise ValueError("different workload forecast for "+key)
        extras.extend([str(LOCK),str(PRIOR),str(POLICY),*SCRIPTS])
    failed=root/"results"/key/"startup.json"
    if failed.exists():
        item=read(failed)
        attempt="rejected/"+key+"-startup-01/serial.txt"
        if (item["serial"]!=attempt or digest(root/attempt)!=item["sha256"] or
            item["image"]!=data["image"] or item["repeat"]!=data.get("audit") or
            b"LENS BOOT" in (root/attempt).read_bytes()):
            raise ValueError("inconsistent interrupted boot evidence")
        extras.append(attempt)
    if (root/"results"/key/"object-control.json").exists():
        from object_control import process as object_check
        control=object_check(root,key)
        extras.append("analysis/objects/"+control["control"]+".json.gz")
    if (root/"results"/key/"linepaths.json").exists():
        from linepaths import CPP,PACKAGES,check as check_adapter
        check_adapter(root,key)
        extras += [CPP,PACKAGES,"tools/linepaths.py"]
    if key in ("plainbase","plainopt"):
        extras += ["config/plain.config","config/entry-control.json"]
    if key=="plainopt":
        extras += ["config/feedback.json","tools/feedback-cc","tools/locality-cc"]
    if key.startswith("arm"):
        extras += ["config/arm64.config","config/arm-runtime.json"]
    if key=="broadopt":
        folder=root/"analysis/wide-headers"
        if folder.exists():
            extras.extend(str(p.relative_to(root)) for p in sorted(folder.iterdir()) if p.is_file())
    if "one_test" in data:
        extras+=["tools/one_test.py","tools/guest_boot.py"]
    if "probe_guard" in data:
        from probe_guard import TOOL,POLICY,paths as guard_paths
        extras+=[TOOL,POLICY,*[str(p.relative_to(root)) for p in guard_paths(root,key)]]
    if key in ("rvbase","rvstack"):
        from rv_inputs import receipt as rv_receipt
        result,paths=rv_receipt(root,key)
        data["riscv"]=result
        data["linked_inputs"]={key:result["components"]}
        extras+=paths
    if key in ("armplus","armplusstack"):
        import arm_inputs
        result,paths=arm_inputs.receipt(root,key)
        data["linked_inputs"]={key:result}
        extras+=paths
    if key in ("tuned","adapted"):
        import storage, volumes
        storage_docs=storage.record(key,root=root)
        data["storage"]={k:tag(v) for k,v in storage_docs.items()}
        extras.extend([storage.INIT,storage.CHECK,volumes.PACKAGES])
        for folder in (root/storage.PATH/key,root/storage.LOG/key,root/volumes.DEST):
            extras.extend(str(p.relative_to(root)) for p in sorted(folder.rglob("*")) if p.is_file())
    if key in ("broadbase","broadstack","broadopt","zpages"):
        import linked_inputs
        data["linked_inputs"]={}
        for cohort in linked_inputs.wide_keys(key):
            data["linked_inputs"][cohort],paths=linked_inputs.receipt(root,cohort)
            extras.extend(paths)
    if key=="joint":
        from joint_study import evidence_files
        extras+=evidence_files(root)
    if key=="zpages":
        from zramstudy import linked_files
        extras+=linked_files(root)
    if key in ("broadpilot","broadcov"):
        from broad_coverage import SETUPS
        group=SETUPS[key]
        extras+=[group.config,group.source,group.inputs,group.notes,group.prefix,
                 "config/coverage-runtime.json","tools/broad_coverage.py"]
        if key=="broadpilot":
            for name in ("broadcov-counter-01","broad-startup-01"):
                extras+=[p.relative_to(root).as_posix() for p in sorted(
                    (root/"rejected"/name).rglob("*")) if p.is_file()]
        if key in ("broadpilot","broadcov"):
            extras.append("tools/diagnostics.py")
    if key=="broadopt":
        extras+=["config/broad-feedback.json","tools/wideopt.py","tools/broad_coverage.py",
                 "models/locality/plan-compiler.json","config/compiler-policy.json","tools/locality-cc"]
    if key in ("broadbase","broadstack","broadopt"):
        import modules, storage, volumes, components_map
        import schema_probe
        data["proc_schema"],paths=schema_probe.receipt(key,root)
        extras.extend(paths)
        proof=modules.record(key,root=root)
        if key=="broadbase":
            extras+=storage.mount_evidence(root)
            extras.extend(str(p.relative_to(root)) for p in sorted(
                (root/"rejected/schema-comparison-01").glob("*")) if p.is_file())
        components_map.verify(root,key,table=None)
        extras.append(str(components_map.path(root,key).relative_to(root)))
        storage_docs=storage.record(key,root=root)
        data["storage"]={k:tag(v) for k,v in storage_docs.items()}
        extras.extend(["tools/storage.py","tools/volumes.py",storage.INIT,storage.CHECK,volumes.PACKAGES])
        for folder in (root/storage.PATH/key,root/storage.LOG/key,root/volumes.DEST):
            extras.extend(str(p.relative_to(root)) for p in sorted(folder.rglob("*")) if p.is_file())
        data["loadable"]=tag(proof)
        extras += ["config/broad.config","config/runtime.json","tools/widen.py",
                   "tools/modules.py",modules.INIT,"config/manifest.json","config/debian-filesystems.json",
                   "results/loadable/"+key+".json",f"logs/loadable/{key}/serial.txt",f"logs/loadable/{key}/inputs.json"]
        extras.extend(str(p.relative_to(root)) for p in sorted((root/modules.TEMPLATE).glob("*")) if p.is_file())
    if key == "coverage":
        extras += ["config/feedback.json","config/gcov.config","config/coverage-runtime.json"]
        if (root/"notes/coverage-gcc14.tar.zst").is_file():
            extras.append("notes/coverage-gcc14.tar.zst")
    if key=="refreshcov":
        extras += ["config/edited-feedback.json","config/gcov.config","config/coverage-runtime.json",
                   "notes/edited-gcc14.tar.zst","notes/edited-source-root.txt"]
    if key=="adapted":
        extras += ["config/edited-feedback.json","config/combined-feedback.json","models/selection.json"]
    if data.get("audit"):
        extras += ["config/arm-audit-runtime.json" if key.startswith("arm") else "config/rv-audit-runtime.json" if key in ("rvbase","rvstack") else "config/audit-runtime.json", f"logs/validation/{key}/trial.json",
                   f"logs/validation/{key}/serial.txt"]
    if key != "base" and (root / "results" / key / "compiler.json").exists():
        extras += ["config/broad-feedback.json" if key=="broadopt" else "config/feedback.json","tools/feedback-cc"]
    if data.get("history"):
        extras += [f"analysis/{key}/binary.json"]
    if data.get("inline"):
        extras += ["config/compiler-policy.json","tools/locality-cc","models/locality/plan-compiler.json"]
    for rel in extras:
        files[rel] = digest(root / rel)
    if prior:
        if prior["update"] != data:
            raise ValueError("refuse to replace an existing evidence record")
        return prior
    entry = dict(build=key, number=len(records), previous=records[-1]["hash"] if records else None,
                 update=data, files=files)
    entry["hash"] = tag(entry)
    # Restore earlier labels from verified indexes. Only the proposed revision
    # needs a new score. The verifier still replays the entire sequence.
    from pathbook import learn as learn_locations
    can_restore=all((root/"models/locations"/(e["build"]+".json.gz")).is_file()
                    and (root/"analysis/locations"/(e["build"]+".json")).is_file() for e in records)
    learn_locations([*records,entry],root,quiet=True,incremental=can_restore)
    path = root / "models/ledger.jsonl"
    with path.open("a") as f:
        f.write(canon(entry).decode() + "\n")
    return entry


def check_audit(root, key, full=False):
    parent = reference_build(key)
    base = trial(root,parent,"validation/"+parent,"audit")
    t = trial(root,key,"validation/" + key,"audit",require_full=full)
    compare_runtime(base,t,partial=not full)
    if any(base["audit"][0][k] != t["audit"][0][k] for k in ("schema","chunk_reads")):
        raise ValueError("audit schema changed")
    return t


def record_coverage(root, key):
    m = identity(root,key)
    cert = units(root,key)
    train,panel = [trial(root,key,key+"/"+k,"coverage",require_full=k=="panel")
                   for k in ("train","panel")]
    compare_runtime(panel,train,partial=True)
    expected = [r["id"] for r in cases() if r["split"] == "train"]
    if list(train["cases"]) != expected:
        raise ValueError("incorrect training partition")
    ref=reference_build(key)
    base = trial(root,ref,ref+"/m01")
    if base["checks"] != panel["checks"]:
        raise ValueError("application contract mismatch")
    if key in ("broadpilot","broadcov"):
        from broad_coverage import description,check_settings,SETUPS,GCOV_RULE,EXCEPT
        group=SETUPS[key]
        from deps import settings
        diff=check_settings(settings(root/group.source),settings(root/group.config))
        expected=dict(source=digest(root/group.source),target=digest(root/group.config),changes=diff,
                      scope="built-in only",rule=GCOV_RULE,excluded=[EXCEPT])
        if (m["modules"] or m.get("scope")!="built-in only" or
                tag(expected)!=tag(read(root/"results"/key/"configuration.json")) or
                read(root/"config/actions.json")[key]!=description(group)):
            raise ValueError("different wide training scope")
        profile=read(root/group.inputs)
        if str(Path(EXCEPT).with_suffix(".gcda")) in profile["files"]:
            raise ValueError("unexpected network counter")
    else:
        profile=read(root/"config/feedback.json")
    cov = read(root / "results" / key / "coverage-summary.json")
    if (profile["trial"] != tag(train) or cov["input"] != panel["artifacts"]["coverage.tar.gz"]
            or train["gcda"] != profile["exported"] or panel["gcda"] != cov["translation_units"]):
        raise ValueError("inconsistent coverage records")
    data = dict(role="coverage",parent=ref,image=m["image"], index=m["index_hash"],
                config=m["config"],changed=m["changed"], tests=cert, feedback=tag(profile),
                training=tag(train), panel=tag(panel), summary=tag(cov))
    if key=="broadcov" and any(r["build"]=="broadpilot" for r in ledger(root)):
        from diagnostics import pairing
        data["diagnostics"]=tag(pairing(root,write=True))
    entry = append(root,key,data)
    print("ledger", entry["number"], key, entry["hash"][:14], cov["hit_lines"],"measured lines", flush=True)
    return cov


def composite(s, key, data):
    from confirm import plan
    from stack import forecast
    root = s.root
    model, dest = root / "models" / key, root / "results" / key
    locked = read(model / "confirmation.json")
    fore = read(model / "forecast.json")
    if plan(s,key) != locked or forecast(s,key) != fore:
        raise ValueError("combination did not match locked plan")
    n = len(locked["order"])
    baseline = [trial(root, "base", f"{key}/p{i+1:02d}-base") for i in range(n)]
    runs = [trial(root, key, f"{key}/p{i+1:02d}-change") for i in range(n)]
    stats,change = summary(s,key,runs,baseline,paired=True)
    if key=="tuned" and locked.get("controls"):
        from components import calculate
        controls=calculate(s,locked,runs,baseline)
        data["components"]=tag(controls)
        stats["components"]={k:{name:v[name] for name in (
            "reference","build","all","kernel_plus_user","non_monitor","review","repeats")}
            for k,v in controls["contrasts"].items()}
        stats["interactions"]={k:v for k,v in controls["interaction_cost_pp"].items()
                               if k in ("all","kernel_plus_user","non_monitor")}
    if key=="adapted":
        control=[trial(root,"tuned",f"{key}/p{i+1:02d}-previous") for i in range(n)]
        earlier, _=summary(s,key,runs,control,paired=True)
        earlier["reference"]="tuned"
        save(dest/"paired-refresh.json",earlier)
        data["retrain_comparison"]=tag(earlier)
        stats["refresh"]={k:earlier[k] for k in ("reference","all","kernel_plus_user","non_monitor",
                                                 "train","holdout","review","repeats")}
    if n < 7:
        raise ValueError("insufficient pair count")
    members = s.actions[key]["members"]
    previous = {x["build"]:x["hash"] for x in ledger(root)}
    if any(k not in previous for k in members):
        raise ValueError("register donors first")
    prior = np.asarray([fore["cases"][name]["predicted_pp"] for name in s.ids])
    plain = dict(cases={name:dict(predicted_pp=row["additive_pp"]) for name,row in fore["cases"].items()})
    stats.update(forecast=score(s,fore,change), additive=score(s,plain,change), members=members,
                 gate=None, primary=s.actions[key]["primary"])
    stats["all_errors"] = {k:rfloat(np.mean(np.abs(change - [doc["cases"][name]["predicted_pp"]
                                                         for name in s.ids])))
                           for k,doc in (("interaction",fore),("additive",plain))}
    save(dest / "score.json", {k:stats[k] for k in ("forecast","additive","all_errors")})
    released = s.fit(members,range(len(s.ids)),change,n,prior=prior)
    released.update(teacher=tag(fore),prior=prior.tolist(),evaluation=digest(dest / "score.json"))
    save(model / "released.json",released)
    data.update(role="composite", parent="base", spec=tag(s.actions[key]), model=tag(released),
                teachers={k:previous[k] for k in members}, forecast=tag(fore), plan=tag(locked),
                audit=tag(check_audit(root,key,full=True)), measurements=stats["trial_ids"],
                controls=stats["baseline_ids"])
    return stats


def record(key, root=ROOT):
    if key=="joint":
        from joint_study import register
        return register(root)
    if key=="zpages":
        from zramstudy import register
        return register(root)
    if key in ("plainbase","plainopt"):
        from noentry import register
        return register(key,root)
    if key in ("armbase","armstack","armplus","armplusstack","rvbase","rvstack","broadbase","broadstack","broadopt"):
        from transfer import record_transfer
        return record_transfer(key,root)
    if key in ("coverage","broadpilot","broadcov"):
        return record_coverage(root,key)
    if key == "refreshcov":
        from refresh import register
        return register(root)
    s = Surface(root)
    dest = root / "results" / key
    model = root / "models" / key
    m = identity(root, key)
    unit = units(root, key)
    provenance = check_profile(root, key)
    data = dict(image=m["image"], index=m["index_hash"], config=m["config"],
                changed=m["changed"], tests=unit, **provenance)
    if key == "base":
        stats, _ = summary(s, key, s.baseline)
        data.update(role="baseline", input_hash=s.input_hash, measurements=stats["trial_ids"])
    elif (model / "screen.json").exists():
        early = read(model / "early.json")
        train = read(model / "training.json")
        plan = read(model / "plan.json")
        screen = read(model / "screen.json")
        spec = s.actions[key]
        if (plan["spec"] != spec or plan["image"] != m["image"] or
                sorted(spec["files"]) != m["changed"] or
                plan["patch"] != digest(root / spec.get("recipe", "patches/" + key + ".patch")) or
                early["plan_hash"] != tag(plan) or train["early_hash"] != tag(early) or
                train["input_hash"] != s.input_hash or screen["model_hash"] != tag(train)):
            raise ValueError("inconsistent provenance")
        n = len(train["measurement_hashes"])
        runs = [trial(root, key, f"{key}/m{i+1:02d}") for i in range(n)]
        stats, change = summary(s, key, runs)
        if stats["trial_ids"] != train["measurement_hashes"]:
            raise ValueError("different measurements")
        if train["targets"] != [s.ids[i] for i in s.train]:
            raise ValueError("holdout leakage")
        if set(early["targets"]) - set(train["targets"]):
            raise ValueError("holdout in active subset")
        regenerated = s.fit([key], s.train, change[s.train], n)
        if any(train[k] != v for k,v in regenerated.items()):
            raise ValueError("model could not be reproduced")
        expected_plan=s.design(key,plan["budget"])
        if any(plan[k]!=v for k,v in expected_plan.items()):
            raise ValueError("active selection cannot be replayed")
        names=[s.ids[i] for i in s.train]
        primary=spec["primary"]
        if set(primary)-set(names) or not primary or n<read(root/"config/protocol.json")["min_screen_repeats"]:
            raise ValueError("unregistered training decision")
        center=np.median(np.vstack([amount(t,names) for t in runs]),axis=0)
        total=100*(1-center.sum()/s.base[s.train].sum())
        primary_gain=np.median([change[s.ids.index(k)] for k in primary])
        expected_screen=dict(action=key,primary=primary,primary_median_pp=rfloat(primary_gain),
                         train_total_pp=rfloat(total),gate=bool(primary_gain>=1 or total>=.4),
                         review=[s.ids[i] for i in s.train if change[i]<-2],
                         train={s.ids[i]:rfloat(change[i]) for i in s.train},model_hash=tag(train))
        if screen!=expected_screen:
            raise ValueError("screen decision cannot be derived from training evidence")
        order = [x["case"] for x in plan["selected"]]
        probed = [trial(root, b, key + "/probe-" + role, require_full=False)
                  for b, role in (("base", "base"), (key, "change"))]
        compare_runtime(*probed)
        if any(set(t["cases"])!={"noop",*order} for t in probed):
            raise ValueError("unplanned calibration jobs")
        compare_runtime(s.baseline[0], probed[0], partial=True)
        if early["calibration_hashes"] != [tag(t) for t in probed]:
            raise ValueError("probe inputs changed")
        y = signed_delta(*(amount(t,order) for t in probed))
        probe_model = s.fit([key],[s.ids.index(n) for n in order], y)
        if any(early[k] != v for k,v in probe_model.items()):
            raise ValueError("early model could not be reproduced")
        stats.update(early=score(s, early, change), training=score(s, train, change),
                     gate=screen["gate"], primary=spec["primary"],
                     primary_median_pp=screen["primary_median_pp"])
        # Labels for all jobs enter memory only after saving the out-of-sample scores.
        save(dest / "score.json", {k:stats[k] for k in ("early","training")})
        memory = s.fit([key], range(len(s.ids)), change, n)
        memory.update(teacher=tag(train), evaluation=digest(dest / "score.json"))
        save(model / "released.json", memory)
        data.update(role="single", parent="base", model=tag(memory), spec=tag(spec),
                    gate=screen["gate"], measurements=stats["trial_ids"])
    elif (model / "confirmation.json").is_file():
        stats = composite(s,key,data)
    else:
        raise ValueError("use a measured action or base")
    if (model / "inferred.json").is_file():
        from changes import compare, infer
        delta=compare(root,key)
        inferred=infer(s,delta)
        if (read(model/"binary-delta.json")!=delta or read(model/"inferred.json")!=inferred
            or (s.actions[key].get("automatic") and inferred["features"]!=s.actions[key]["features"])):
            raise ValueError("automatically selected features do not reproduce")
        data.update(inference=tag(inferred), audit=tag(check_audit(root,key,full=True)))
    if (dest / "compiler.json").is_file():
        if key=="adapted":
            from refresh import audit,BLEND
            data["refresh"]=audit(root)
            metadata=read(root/BLEND)
        else:
            metadata=read(root/"config/feedback.json")
        profile=read(dest/"compiler.json")
        from feedback import derive
        rows = load_gz(dest/"gcc.json.gz")
        if derive(rows,metadata)!=profile:
            raise ValueError("compiler summary differs from recorded object feedback")
        if (dest/"inline.json").exists():
            from policy import confirm
            data["inline"]=confirm(key,root)
        if profile["training"]!=tag(metadata) or profile["applied"]<1:
            raise ValueError("missing or invalid compiler feedback")
        data.update(feedback=tag(profile), audit=tag(check_audit(root,key,full=True)))
    if (model/"history.json").is_file():
        from memory import History
        data["history"]=tag(History(root).check(key))
    save(dest / "outcomes.json", stats)
    data["outcomes"] = tag(stats)
    entry = append(root, key, data)
    print("ledger", entry["number"], key, entry["hash"][:14], "total",
          stats["all"]["change_pp"], "holdout", stats["holdout"]["change_pp"], flush=True)
    return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("keys", nargs="*")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    if args.verify:
        entries = ledger(args.root)
        print("Verified", len(entries), "ledger entries through", entries[-1]["hash"] if entries else "empty")
    for name in args.keys:
        record(name, args.root)
