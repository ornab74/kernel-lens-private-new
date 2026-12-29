#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Replay the evidence from the sealed recordings. Never boots a guest."""
import argparse
from pathlib import Path
import json
import hashlib
import gzip
import lzma
from library import accepted
import re
import tarfile
import shutil
import subprocess as sp
import tempfile
import sys
from provenance import ROOT, RELEASE, ARCHIVE_SHA, digest, load_gz, check
from surface import read, tag, trial
from learn import ledger, identity, record, units, check_audit
from build import patch_files


def stream(archive,wanted):
    codec = accepted(archive)
    index=load_gz(ROOT/"config/release.json.gz")["files"]
    missing=set(index)
    keep={}
    extra={}
    opener = gzip.open if codec=="gz" else lzma.open
    with opener(archive,"rb") as datafile, tarfile.open(fileobj=datafile, mode="r|") as tar:
        for m in tar:
            if m.isdir():continue
            if not m.name.startswith(RELEASE+"/"):
                raise ValueError("wrong release label")
            name=m.name[len(RELEASE)+1:]
            if m.issym():
                if name not in index:
                    extra[name]=m.linkname
                    continue
                current=["link",m.linkname]
            elif m.isfile():
                data=tar.extractfile(m).read()
                current=[len(data),hashlib.sha256(data).hexdigest()]
                if name in wanted:keep[name]=data
            else:
                raise ValueError("unexpected archive member type "+name)
            if index.get(name)!=current or name not in missing:
                raise ValueError("different contents in source archive "+name)
            missing.remove(name)
    if extra!=read(ROOT/"config/release-links.json"):
        raise ValueError("upstream directory symlink mismatch")
    if missing or wanted-set(keep):
        raise ValueError("release comparison incomplete")
    print("verified",len(index),"indexed upstream entries against the original archive",
          "and",len(extra),"additional directory links",flush=True)
    return keep


def patches(rows,source=None,archive=None):
    assignments={}
    wanted=set()
    for e in rows:
        name=e["build"]
        path=ROOT/"patches"/(name+".patch")
        changed=e["update"]["changed"]
        if not changed:continue
        if sorted(patch_files(path))!=sorted(changed):
            raise ValueError("patch changed different files "+name)
        assignments[name]=(path,changed)
        wanted.update(changed)
    if archive:originals=stream(archive,wanted)
    elif source:
        check(source,ROOT/"config/release.json.gz",[])
        originals={p:(source/p).read_bytes() for p in wanted}
    else:return
    for n,(patch,files) in assignments.items():
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            for p in files:
                f=base/p
                f.parent.mkdir(exist_ok=True,parents=True)
                f.write_bytes(originals[p])
            sp.run(["patch","-s","--batch","--forward","-p1","-F0","-i",patch],
                   cwd=base,check=True)
            for p in files:
                if digest(base/p)!=digest(ROOT/"builds"/n/"source"/p):
                    raise ValueError(f"mismatch in {n} {p}")
        print("recreated",n,len(files),"source files",flush=True)


def verify(args):
    chain=ROOT/"models/ledger.jsonl"
    before=digest(chain)
    rows=ledger(ROOT)
    if args.coverage:
        from notes import replay
        replay(2,args.source)
    if not rows:
        raise ValueError("empty ledger")
    patches(rows,args.source,args.archive)
    from registration_cost import review as check_cost
    for summary in check_cost(ROOT,rows):
        print("Validated timing arithmetic and registered source labels through",summary["build"],flush=True)
    import deps
    from check_recipe import review as recipes
    for proof in recipes(ROOT,rows):
        print(proof["build"],"verified clean rebuild record and recipe inputs",flush=True)
    from wide_replay import review as incremental
    for proof in incremental(ROOT,rows):
        print(proof["key"],"verified incremental rebuild from",proof["starting"],
              "and",proof["after"]["count"],"module hashes",flush=True)
    from check_replay_mismatch import review as diagnostics
    for event in diagnostics(ROOT,rows,args.elf):
        print(event["build"],"non-identical replay kept outside accepted recipes",event["changed"],flush=True)
    anchored=deps.checkpoint(ROOT,rows)
    if anchored:
        print("Dependency checkpoint covers",len(anchored["files"]),"builds and",len(anchored["graphs"]),"graphs",flush=True)
    graphs={}
    for e in rows:
        n=e["build"]
        u=e["update"]
        m=identity(ROOT,n)
        if n in ("armplusstack","rvstack"):
            from probe_guard import assess as check_guard
            if tag(check_guard(ROOT,n))!=u.get("probe_guard"):
                raise ValueError("different donor sensitivity result "+n)
        if n=="broadopt" and args.recompute:
            import wideopt
            if read(ROOT/"results/broadopt/wide-proof.json")["map_additions"]:
                print(n,"reproduced generated header",wideopt.regenerate(ROOT,args.source,args.archive))
        if n in ("broadopt","armplusstack","rvstack") and not args.recompute:
            from one_test import evaluate
            replay=evaluate(ROOT,n,read(ROOT/"results"/n/"outcomes.json"),replay=False)
            if u.get("one_test")!=tag(replay):
                raise ValueError("mismatched single-job forecast "+n)
        if n in ("rvbase","rvstack"):
            from rv_inputs import receipt as rv_receipt
            r=rv_receipt(ROOT,n)[0]
            if u.get("riscv")!=r or u.get("linked_inputs")!={n:r["components"]}:
                raise ValueError("unregistered RISC-V build inputs")
        if n in ("armplus","armplusstack"):
            from arm_inputs import receipt as arm_inputs
            if u.get("linked_inputs")!={n:arm_inputs(ROOT,n)[0]}:
                raise ValueError("unregistered Arm64 module sources "+n)
        if n in ("broadbase","broadstack","broadopt"):
            from modules import record as loaded
            receipt=loaded(n,root=ROOT)
            if u.get("loadable")!=tag(receipt):
                raise ValueError("unregistered module evidence "+n)
            print(n,"checked fixture, load and removal of",len(receipt["loaded"]),
                  "modules,",receipt["observed"],"distinct traced entries",flush=True)
        if (ROOT/"results"/n/"object-control.json").is_file():
            from object_control import process as object_check
            print(n,"object comparison",object_check(ROOT,n)["counts"],flush=True)
        if (ROOT/"results"/n/"linepaths.json").is_file():
            import linepaths
            linepaths.check(ROOT,n)
        if (ROOT/"dependencies"/(n+".json")).is_file():
            d,_=deps.verify(ROOT,n,graphs)
            print(n,"checked",d["edges"],"Kbuild file edges",flush=True)
        elif (ROOT/"dependencies"/"complete.json").exists():
            raise ValueError("dependency record missing for "+n)
        if (ROOT/"analysis/rebuilds"/(n+".json")).exists():
            from rebuild_check import check as check_repeat
            check_repeat(ROOT,n)
        if m["image"]!=u["image"] or m["index_hash"]!=u["index"] or units(ROOT,n)!=u["tests"]:
            raise ValueError("inconsistent binary or KUnit summary "+n)
        if u.get("spec") and u["spec"]!=tag(read(ROOT/"config/actions.json")[n]):
            raise ValueError("action modified "+n)
        if (ROOT/"logs/validation"/n/"trial.json").is_file():
            check_audit(ROOT,n,u["role"] in ("transfer","composite"))
        if args.elf is not None:
            if not (args.elf/n).is_file() or digest(args.elf/n)!=m["elf"]:
                raise ValueError("missing or different debug file for "+n)
        if args.recompute:
            record(n)
        print("OK",n,"build",m["image"][:14],"ledger",e["hash"][:14],flush=True)
    if (ROOT/"results/storage").is_dir():
        import storage
        storage.verified(ROOT,full=args.recompute)
        panels=storage.review(ROOT,rows)
        for key in sorted({d["build"] for d in panels}):
            storage.record(key,root=ROOT)
    if any(row["build"]=="armplus" for row in rows):
        import probe_fit
        probes=probe_fit.run(ROOT,args.recompute,args.source,args.archive)
        print("Compiler probe replay checked",probes["calibration"]["units"],"x86-64 and",
              probes["requested"],"Arm64 requests",flush=True)
    if (ROOT/"models/module-fit/policy.json").is_file():
        import module_fit,components_map
        for item in module_fit.entries_for(rows):
            components_map.verify(ROOT,item["build"])
        if args.recompute:
            module_fit.run(rows,args.source,args.archive,check=True)
        else:
            module_fit.review(ROOT,rows)
    if (ROOT/"models/localizer/policy.json").is_file():
        import localizer
        import rank_state
        if (ROOT/rank_state.HOME/"policy.json").exists():
            if args.recompute:
                rank_state.advance(rows,args.source,args.archive,check=True)
            else:
                rank_state.existing(ROOT,rows,rank_state.policy(ROOT))
            print("Checked source ranker training updates on",len(rows),"builds",flush=True)
        elif args.recompute:
            localizer.run(rows,args.source,args.archive,check=True)
        else:
            localizer.validate(ROOT,rows)
    if (ROOT/"models/line-transfer/policy.json").is_file():
        from line_panel import review as review_lines
        projections=review_lines(ROOT,rows)
        if args.recompute:
            from line_transfer import walk as replay_lines
            computed=replay_lines(ROOT,rows,args.source,args.archive,args.elf,check=True)
            if computed!={k:v["after"] for k,v in projections.items()}:
                raise ValueError("line-transfer replay differs")
            if args.elf:
                from next_lines import verify_independent
                verify_independent(ROOT,rows,args.elf,args.source,args.archive)
        print("Verified source-line predictions across",len(projections),"builds",flush=True)
    if (ROOT/"models/first-lines/protocol.json").is_file():
        from first_panel import export as check_first_lines
        first_records=check_first_lines(ROOT,rows,check=True)
        if args.recompute:
            from first_lines import walk as replay_first
            replay_first(rows,ROOT,args.source,args.archive,args.elf,check=True)
        print("Verified first-appearance history for",len(first_records),"builds",flush=True)
        if (ROOT/"models/entry-confidence/plan.json").exists():
            from confidence_panel import export as check_confidence
            confidence=check_confidence(ROOT,rows,check=True)
            print("Verified confidence audit for",list(confidence["builds"]),flush=True)
    if (ROOT/"models/review/policy.json").is_file():
        import review_order
        docs=review_order.run(rows,check=True)
        print("Replayed all four file review orders on",sum(r["offers"] for r in docs),"assignments",flush=True)
    if args.recompute:
        from pathbook import learn as replay_locations
        replay_locations(rows,check=True)
        if (ROOT/"analysis/neighbors").is_dir():
            from neighbors import evaluate as verify_neighbors
            verify_neighbors(rows,images=args.elf,check=True,recapture=bool(args.elf))
        if (ROOT/"results/tree.json.gz").is_file():
            from footprint import review as verify_matrix
            verify_matrix(rows,check=True)
        if (ROOT/"analysis/file-jobs").is_dir():
            from filejobs import review as verify_jobs
            verify_jobs(rows,check=True)
        from budget import evaluate as replay_budgets
        replay_budgets(check=True)
        if (ROOT/"analysis/residuals").is_dir():
            from residuals import review as verify_bands
            verify_bands(rows,check=True)
        from changes import all_changes
        all_changes()
        from memory import review
        review()
        if (ROOT/"results/exporter/scores.json").is_file():
            from exporter import evaluate
            evaluate()
        if (ROOT/"models/selection.json").exists():
            from select_final import decide
            if decide()!=read(ROOT/"models/selection.json"):
                raise ValueError("selection differs from the training decision")
        for f in sorted((ROOT/"results/applications").glob("*/scores.json")):
            from applications import evaluate
            evaluate(f.parent.name)
        for f in sorted((ROOT/"results/exporter").glob("*/scores.json")):
            from monitoring import evaluate as evaluate_scrapes
            evaluate_scrapes(f.parent.name)
        if (ROOT/"models/postgres/lock.json").exists():
            from postgres import evaluate as evaluate_database
            evaluate_database(check=True)
        from entryapps import SUITES, PLAIN, WIDE, evaluate as replay_control
        for group in (PLAIN,WIDE):
            completed=[s for s in SUITES if (group.results/(s+".json")).is_file()]
            if completed:
                if completed!=list(SUITES)[:len(completed)]:
                    raise ValueError("missing earlier transfer panel")
                # This recursively verifies every earlier fit and its paired measurements.
                replay_control(completed[-1],check=True,group=group)
    if (args.recompute or args.coverage) and (ROOT/"results/hardware/union.json").exists():
        from hardware import replay as replay_hardware
        replay_hardware(notes=args.coverage)
    for item in rows:
        if item["build"]=="broadcov" and item["update"].get("diagnostics"):
            from diagnostics import pairing
            if tag(pairing(ROOT))!=item["update"]["diagnostics"]:
                raise ValueError("different diagnostic control")
    if args.coverage:
        from broad_coverage import SETUPS,produce
        for item in rows:
            if item["build"] in SETUPS:
                produce(args.source,panel=SETUPS[item["build"]])
    if args.coverage and any(r["build"]=="refreshcov" for r in rows):
        from refresh import replay as replay_refresh
        replay_refresh()
    if (ROOT/"results/exposure/summary.json").exists():
        import extended
        import reach
        for panel in extended.PANELS:
            extended.observe(panel)
        reach.verify()
        if args.coverage:
            extended.replay()
            reach.replay()
    if args.recompute:
        if (ROOT/"results/counter-native.json").is_file():
            from native_counters import study as verify_counters
            from counter_panel import export as verify_periods
            verify_counters("verify",ROOT)
            verify_periods(ROOT,check=True)
        if (ROOT/"analysis/formatter-replay").exists():
            from formatter_replay import publish as verify_relocation
            verify_relocation(ROOT)
        if (ROOT/"results/host-mix.json").exists():
            from host_mix import study as verify_host_mix
            from host_panel import export as verify_host_csv
            verify_host_mix("verify",ROOT)
            verify_host_csv(ROOT,check=True)
        if (ROOT/"results/formatter-kernel.json").exists():
            from formatter_transfer import execute as verify_substitution
            verify_substitution("verify",root=ROOT)
            from formatter_panel import export as verify_substitution_data
            verify_substitution_data(ROOT,check=True)
        if (ROOT/"results/entry-scope.json").exists() or (ROOT/"models/entry-scope/forecast.json").exists():
            from entry_scope import execute as verify_regions
            from scope_panel import export as verify_region_csv
            verify_regions("verify",root=ROOT)
            verify_region_csv(ROOT,check=True)
        if any(entry["build"]=="fieldmix" for entry in rows):
            from mix_study import execute as verify_mix
            from mix_panel import export as verify_mix_csv
            verify_mix("verify",root=ROOT)
            verify_mix_csv(ROOT,check=True)
        if (ROOT/"results/collector-transfer.json").exists():
            from collector_transfer import study as verify_collectors
            from collector_panel import export as verify_collector_csv
            verify_collectors("verify",root=ROOT)
            verify_collector_csv(ROOT,check=True)
        from boundaries import review as audit_intervals
        boots,checks=audit_intervals(ROOT,strict=True)
        if (ROOT/"results/summary.json").is_file():
            report=read(ROOT/"results/summary.json")
            if ("boundaries" in report and report["boundaries"]!=checks):
                raise ValueError("different measurement boundary summary")
            if "matched" in report:
                from comparisons import prepare
                if tag(prepare(ROOT,rows,boots,check=True))!=report["matched"]:
                    raise ValueError("different matched effects")
                from scorecard import publish
                publish(ROOT,check=True)
                if (ROOT/"results/wide-workloads.json").is_file():
                    from wide_summary import export as verify_wide
                    verify_wide(ROOT,check=True)
        print("Count boundaries checked",checks["intervals"],"in",len(boots),"boots",flush=True)
    if before!=digest(chain):
        raise ValueError("replay changed the ledger")
    print("Validated",len(rows),"revisions through",rows[-1]["hash"],flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    group=p.add_mutually_exclusive_group()
    group.add_argument("--archive",type=Path,help="check full source archive and patch bytes")
    group.add_argument("--source",type=Path,help="alternatively use a pristine source tree")
    p.add_argument("--elf",type=Path,help="also verify any local unstripped images")
    p.add_argument("--recompute",action="store_true")
    p.add_argument("--coverage",action="store_true",help="also regenerate GCC counts from notes")
    verify(p.parse_args())
