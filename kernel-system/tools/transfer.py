#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Carry a released x86-64 response to a different kernel configuration or ISA.

The exact same application names are observed in both guests. Frozen x86-64
forecasts are prior means. Fit residuals using only the destination configuration.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import argparse
import json
import shutil
import numpy as np
from surface import ROOT, Surface, save, read, tag, digest, trial, amount, rfloat, compare_runtime
from guest_boot import boot
from learn import (identity, units, check_profile, check_audit, ledger, append, summary, score,
                   signed_delta)

ARM = ("armbase","armstack")
ARMPLUS = ("armplus","armplusstack")
RISCV = ("rvbase","rvstack")
RAW = ARM+ARMPLUS+RISCV
BROAD = ("broadbase","broadstack")
OPTIMIZED = ("broadbase","broadopt")


def family(key):
    if key in RISCV:
        return RISCV
    if key in ARMPLUS:
        return ARMPLUS
    if key in ARM:
        return ARM
    if key in BROAD:
        return BROAD
    if key==OPTIMIZED[1]:
        return OPTIMIZED
    raise ValueError("unknown comparison "+key)


def destination(wide=False,armplus=False,riscv=False):
    if sum((wide,armplus,riscv))>1:
        raise ValueError("select one destination")
    return BROAD if wide else ARMPLUS if armplus else RISCV if riscv else ARM


def configure(root=ROOT,wide=False,armplus=False,riscv=False):
    ref,candidate = destination(wide,armplus,riscv)
    actions = read(root / "config/actions.json")
    base = dict(title="Arm64 original",group="Architecture transfer",files=[],
                description="Arm64 defconfig with KUnit, debug symbols and function profiling. "
                "The built-in drivers run on the QEMU virt machine with a Cortex-A72 CPU.",
                contract="Compare against the Arm64 guest and application checks.")
    source = actions["stack"]
    spec = dict(title="Arm64 selected changes",group="Architecture transfer",
                files=source["files"],features=source["features"],primary=source["primary"],
                description="The same selected Linux source patch, rebuilt for Arm64. "
                "The x86-64 model supplies the starting prediction for each job.",
                contract="Use matched Arm64 boots and independent checks. Never compare raw "
                "instruction counts between different architectures.",pairs=7)
    if wide:
        base.update(title="Wider x86-64 reference",group="Device configuration",
                    description="The original x86-64 guest with additional drivers, networking, storage and filesystem modules. Module count measures builds, not runtime use.",
                    contract="Keep the application and unit-test inputs fixed across this pair.")
        spec.update(title="Wider x86-64 with source changes",group="Device configuration",
                    description="The same three reporting changes with a larger driver configuration. The earlier x86-64 model supplies a frozen prediction.",
                    contract="Only compare counts within this configuration. Verify hardware outputs and load selected modules separately.")
    if armplus:
        base.update(title="Wider Arm64 reference",group="Device configuration",
                    description="The Arm64 guest with additional driver and audio modules. It preserves the original Arm64 unit tests.",
                    contract="Check output on the same virtual hardware and compare counts within this configuration.")
        spec.update(title="Wider Arm64 with source changes",group="Device configuration",
                    description="The same three reporting edits on the wider Arm64 build. The initial forecast comes from the original x86-64 model.",
                    contract="Use matched Arm64 guests with identical inputs and the wider Arm64 configuration.")
    if riscv:
        base.update(title="RISC-V original",
                    description="Linux RISC-V defconfig with KUnit, debug symbols and entry profiling in the QEMU virt machine with OpenSBI.",
                    contract="Check the same fixture, workload outputs and RISC-V unit suite before comparison.")
        spec.update(title="RISC-V selected changes",
                    description="Three reporting edits compiled for RISC-V. Compare performance against the matched RISC-V reference.",
                    contract="Require the same outputs in each matched pair. Keep RISC-V instruction counts separate from x86-64 and Arm64.")
    for n,value in [(ref,base),(candidate,spec)]:
        if n in actions and actions[n] != value:
            raise ValueError("action differs")
        actions[n] = value
    path = root / "patches" / (candidate+".patch")
    patch = root / "patches/stack.patch"
    if path.exists() and digest(path) != digest(patch):
        raise ValueError("different source change for transfer")
    if not path.exists():
        shutil.copyfile(patch,path)
    (root / "config/actions.json").write_text(json.dumps(actions,indent=2)+"\n")


def visit(root, key, folder, mode, runtime):
    path = root / "logs" / folder
    if not (path / "trial.json").exists():
        image = "Image" if key in RAW else "bzImage"
        boot(root / "builds" / key / image,runtime,path,mode,timeout=4800)
    return trial(root,key,folder,mode)


def baselines(runtime, root=ROOT, workers=2,wide=False,armplus=False,riscv=False):
    ref,_ = destination(wide,armplus,riscv)
    with ThreadPoolExecutor(workers) as pool:
        trials = list(pool.map(lambda i:visit(root,ref,f"{ref}/m{i+1:02d}",
                                              "measure",runtime), range(4)))
    for t in trials:
        compare_runtime(trials[0],t)
    return trials


def prior(s,candidate=None):
    if candidate is None:
        _,candidate=family(s.reference)
    if family(candidate)!=(s.reference,candidate):
        raise ValueError("different transfer family")
    teacher="tuned" if candidate==OPTIMIZED[1] else "stack"
    root = s.root
    x86 = read(root / "models" / teacher / "released.json")
    update = next(e for e in ledger(root) if e["build"] == teacher)
    if update["update"]["model"] != tag(x86) or x86["order"] != s.ids:
        raise ValueError("unregistered x86-64 transfer model or different jobs")
    rows = {}
    for n in s.ids:
        row = x86["cases"][n]
        rows[n] = dict(predicted_pp=row["predicted_pp"],status="cross-architecture" if candidate in RAW else "cross-configuration",
                       donors=[["x86-64 / "+n,1.0]])
    return dict(action=candidate,teacher=tag(x86),ledger=update["hash"],targets=[],order=s.ids,
                input_hash=s.input_hash,cases=rows)


def vector(s,doc):
    return np.array([doc["cases"][n]["predicted_pp"] for n in s.ids])


def prepare(s, runtime,candidate=None):
    ref,candidate = family(candidate if candidate is not None else s.reference)
    root = s.root
    model = root / "models" / candidate
    x = prior(s,candidate)
    save(model / "forecast.json", x)
    early = s.probe(candidate,runtime,prior=vector(s,x))
    lock = dict(image=identity(root,candidate)["image"],baseline=identity(root,ref)["image"],
                forecast=tag(x), probe=tag(early), units=tag(units(root,candidate)),
                pairs=s.actions[candidate]["pairs"])
    save(model / "confirmation.json",lock)
    return lock


def measure(runtime,root=ROOT,wide=False,optimized=False,armplus=False,riscv=False):
    ref,candidate = OPTIMIZED if optimized else destination(wide,armplus,riscv)
    from one_test import BANK,probe
    from probe_guard import TARGETS,policy,freeze
    if candidate in TARGETS:
        policy(root,write=True)
    if candidate in BANK:
        probe(candidate,runtime,root)
    s = Surface(root,ref)
    if candidate in TARGETS:
        freeze(root,candidate,s,write=True,confirm=True)
    lock = prepare(s,runtime,candidate)
    print("Locked transfer",tag(lock),flush=True)
    roles={"base":ref,"change":candidate}
    if optimized:
        roles["source"]=BROAD[1]
    with ThreadPoolExecutor(len(roles)) as pool:
        for i in range(1,lock["pairs"]+1):
            order=list(roles)
            offset=(i-1)%len(order)
            order=order[offset:]+order[:offset]
            tests = {role:pool.submit(visit, root, roles[role],
                            f"{candidate}/p{i:02d}-{role}", "measure", runtime) for role in order}
            done={name:t.result() for name,t in tests.items()}
            for t in done.values():
                compare_runtime(s.baseline[0],t)
            totals={name:amount(t,s.ids).sum() for name,t in done.items()}
            print(candidate,i,{name:rfloat(signed_delta(value,totals["change"]))
                               for name,value in totals.items() if name!="change"},flush=True)


def record_transfer(key,root=ROOT):
    ref,candidate=family(key)
    architecture="arm64" if key in ARM+ARMPLUS else "riscv64" if key in RISCV else "x86_64"
    s=Surface(root,ref)
    m=identity(root,key)
    if m.get("arch","x86_64")!=architecture or m["changed"]!=sorted(s.actions[key]["files"]):
        raise ValueError("wrong configuration transfer build")
    unit=units(root,key)
    checks=check_audit(root,key,full=True)
    # Compare only application-level invariants that are architecture-independent.
    reference=trial(root,"base","base/m01")["checks"]
    arm=s.baseline[0]["checks"]
    different={k:[reference[k],arm[k]] for k in arm if reference.get(k)!=arm[k]}
    dest,model=root/"results"/key,root/"models"/key
    save(dest/"cross-checks.json",dict(total=len(arm),differences=different))
    data=dict(image=m["image"],index=m["index_hash"],config=m["config"],changed=m["changed"],
              tests=unit,arch=architecture,audit=tag(checks),spec=tag(s.actions[key]),
              **check_profile(root,key))
    if key==ref:
        stats,_=summary(s,key,s.baseline)
        data.update(role="baseline",measurements=stats["trial_ids"],input_hash=s.input_hash)
    else:
        if digest(root/"patches"/(candidate+".patch"))!=digest(root/"patches/stack.patch"):
            raise ValueError("different patch")
        if not any(e["build"]==ref for e in ledger(root)):
            raise ValueError("register transfer reference first")
        x=prior(s,candidate)
        prior_values=vector(s,x)
        plan=s.design(key)
        plan.update(image=m["image"],patch=digest(root/"patches"/(candidate+".patch")))
        if plan!=read(model/"plan.json") or x!=read(model/"forecast.json"):
            raise ValueError("wrong prior or design")
        order=[r["case"] for r in plan["selected"]]
        a,b=[trial(root,name,candidate+"/probe-"+role,require_full=False)
             for name,role in [(ref,"base"),(candidate,"change")]]
        compare_runtime(s.baseline[0],a,partial=True)
        compare_runtime(a,b)
        measured=signed_delta(amount(a,order),amount(b,order))
        early=s.fit([key],[s.ids.index(n) for n in order],measured,prior=prior_values)
        early.update(prior=prior_values.tolist(),plan_hash=tag(plan),calibration_hashes=[tag(a),tag(b)])
        pairs=s.actions[key]["pairs"]
        lock=dict(image=m["image"],baseline=s.baseline[0]["image"],forecast=tag(x),
                  probe=tag(early),units=tag(unit),pairs=pairs)
        if early!=read(model/"early.json") or lock!=read(model/"confirmation.json"):
            raise ValueError("incorrect calibration or trial sequence")
        bases=[trial(root,ref,f"{key}/p{i+1:02d}-base") for i in range(pairs)]
        changes=[trial(root,key,f"{key}/p{i+1:02d}-change") for i in range(pairs)]
        stats,y=summary(s,key,changes,bases,paired=True)
        if key==OPTIMIZED[1]:
            from wideopt import audit as check_wide
            data.update(check_wide(root))
            sources=[trial(root,BROAD[1],f"{key}/p{i+1:02d}-source") for i in range(pairs)]
            direct=summary(s,key,changes,sources,paired=True)[0]
            control=summary(s,BROAD[1],sources,bases,paired=True)[0]
            matched=dict(compiler_on_edits=direct,edits_alone=control)
            save(dest/"source-comparison.json",matched)
            data["source_control"]=tag(matched)
        calibrated=s.fit([key],s.train,y[s.train],pairs,prior=prior_values)
        calibrated.update(teacher=tag(x),prior=prior_values.tolist())
        save(model/"training.json",calibrated)
        stats.update(early=score(s,early,y),forecast=score(s,x,y),
                     training=score(s,calibrated,y),primary=s.actions[key]["primary"])
        save(dest/"score.json",{k:stats[k] for k in ("forecast","early","training")})
        mem=s.fit([key],range(len(s.ids)),y,pairs,prior=prior_values)
        mem.update(prior=prior_values.tolist(),teacher=tag(calibrated),
                   evaluation=digest(dest/"score.json"))
        save(model/"released.json",mem)
        data.update(role="transfer",parent=ref,measurements=stats["trial_ids"],
                    controls=stats["baseline_ids"],model=tag(mem),forecast=tag(x),plan=tag(lock))
    save(dest/"outcomes.json",stats)
    data["outcomes"]=tag(stats)
    from one_test import BANK,evaluate
    if key in BANK:
        data["one_test"]=tag(evaluate(root,key,stats,write=True))
        from probe_guard import TARGETS,assess
        if key in TARGETS:
            data["probe_guard"]=tag(assess(root,key,write=True))
    entry=append(root,key,data)
    print("ledger",entry["number"],key,entry["hash"][:14],"total",stats["all"]["change_pp"])
    return stats

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("phase",choices=["configure","baselines","measure"])
    p.add_argument("runtime",nargs="?",type=Path)
    group=p.add_mutually_exclusive_group()
    group.add_argument("--wide",action="store_true")
    group.add_argument("--armplus",action="store_true")
    group.add_argument("--riscv",action="store_true")
    p.add_argument("--optimized",action="store_true",help="Measure broadopt in matched groups of three.")
    args=p.parse_args()
    if args.optimized and (not args.wide or args.phase!="measure"):
        p.error("--optimized requires measure --wide")
    if args.phase=="configure":
        configure(wide=args.wide,armplus=args.armplus,riscv=args.riscv)
    elif args.phase=="baselines":
        baselines(args.runtime,wide=args.wide,armplus=args.armplus,riscv=args.riscv)
    else:
        measure(args.runtime,wide=args.wide,armplus=args.armplus,riscv=args.riscv,optimized=args.optimized)
