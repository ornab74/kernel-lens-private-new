# SPDX-License-Identifier: GPL-2.0-only
"""Quantify execution budgets, concentration, changed code and profile reach."""
from collections import Counter, defaultdict
from pathlib import Path
import statistics as stats
import numpy as np
from surface import ROOT, read, rfloat, trial, load_gz, tag

def events(record):
    return sum(row["kernel"]+row["user"] for name,row in record["cases"].items() if name!="noop")


def budget(root,key,parent,outcome,plan):
    order=[x["case"] for x in plan["selected"]]
    if not order or len(order)>4:
        raise ValueError("invalid probe count")
    base,change=[trial(root,build,key+"/probe-"+label,require_full=False)
                 for build,label in [(parent,"base"),(key,"change")]]
    if any(set(r["cases"])!={"noop",*order} for r in [base,change]):
        raise ValueError("wrong probe set")
    cost=events(base)+events(change)
    if outcome["paired"]:
        n=outcome["repeats"]
        full=stats.median([events(trial(root,parent,f"{key}/p{i+1:02d}-base"))+
                           events(trial(root,key,f"{key}/p{i+1:02d}-change")) for i in range(n)])
    else:
        ctrl=[events(trial(root,parent,f"{parent}/m{i+1:02d}")) for i in range(outcome["baselines"])]
        tests=[events(trial(root,key,f"{key}/m{i+1:02d}")) for i in range(outcome["repeats"])]
        full=stats.median(ctrl)+stats.median(tests)
    return dict(build=key,reference=parent,jobs=len(order),selected=" ".join(order),
                probe_pair_events=cost,full_pair_reference=full,
                fraction_pct=rfloat(100*cost/full),early_mae_pp=outcome["early"]["mae_pp"],
                training_mae_pp=outcome["training"]["mae_pp"],
                zero_mae_pp=outcome["early"]["zero_mae_pp"])


def distribution(key,jobs,outcome):
    """Additive shares of the full change, computed before averaging pairs."""
    assert outcome["paired"]
    ids=list(outcome["workloads"])
    x,y=[np.asarray([outcome["workloads"][n][k] for n in ids],dtype=float)
         for k in ("base","candidate")]
    d=y-x
    names=sorted(set(jobs[n]["group"] for n in ids))
    results=[]
    for group in [*names,"reporting","other","all"]:
        def member(n):
            g=jobs[n]["group"]
            report=g in ("utilities","monitor")
            return g==group or group=="all" or (group=="reporting" and report) or (group=="other" and not report)
        selected=np.array([member(n) for n in ids])
        base=x[selected].sum(0)
        raw=d[selected].sum(0)
        within=100*raw/base
        panel=100*raw/x.sum(0)
        leave=[np.median(np.delete(within,j)) for j in range(len(within))]
        results.append(dict(build=key,group=group,workloads=int(selected.sum()),
                            baseline_share_pct=rfloat((100*base/x.sum(0)).mean()),
                            median_kernel_cost_pct=rfloat(np.median(within)),
                            mean_contribution_pp=rfloat(panel.mean()),
                            mean_events=rfloat(raw.mean()),fewer=int(np.sum(raw<0)),
                            pairs=len(within),leave_one_pair_out_min_pct=rfloat(min(leave)),
                            leave_one_pair_out_max_pct=rfloat(max(leave))))
    if (abs(sum(r["mean_contribution_pp"] for r in results[:-3])-results[-1]["mean_contribution_pp"])>1e-7
        or abs(results[-1]["median_kernel_cost_pct"]+outcome["all"]["change_pp"])>1e-7):
        raise ValueError("workload shares disagree with raw pairs")
    return results


def reach(root,registered):
    files=load_gz(root/"config/release.json.gz")["files"]
    totals=defaultdict(Counter)
    def category(path):
        p=Path(path).parts
        if p[0]=="arch" and len(p)>2:
            return "/".join(p[:2])
        if len(p)==1:
            return "root"
        return p[0]
    columns=["release_files","c_h_asm_rust","compiled_x86","mapped_x86","observed_x86",
             "extra_application_x86","compiled_arm64","mapped_arm64","observed_arm64",
             "compiled_broad","mapped_broad","observed_broad",
             "compiled_armplus","mapped_armplus","observed_armplus",
             "compiled_riscv","mapped_riscv","observed_riscv",
             "measurable_lines","hit_lines","branch_edges","hit_edges"]
    for path,item in files.items():
        if item[0]=="link":
            continue
        row=totals[category(path)]
        row["release_files"]+=1
        if Path(path).suffix.lower() in (".h",".c",".s",".rs"):
            row["c_h_asm_rust"]+=1
    for ref,arch in [("base","x86"),("armbase","arm64"),("broadbase","broad"),("armplus","armplus"),("rvbase","riscv")]:
        if ref not in registered:
            continue
        idx=load_gz(root/"builds"/ref/"index.json.gz")
        traces=load_gz(root/"results"/ref/"fields.json.gz")
        mapped={r[1] for r in idx["symbols"] if r[1] in files}
        observed={v[0] for v in traces["loc"].values() if v[0] in files}
        compiled=set(idx["compiled"].values())&set(files)
        for attr,v in [("compiled",compiled),("mapped",mapped),("observed",observed)]:
            for name in v:
                totals[category(name)][attr+"_"+arch]+=1
        if arch=="x86":
            extra=set()
            for addon in ["exporter","applications"]:
                f=root/"results"/addon/"fields.json.gz"
                if f.is_file():
                    extra.update(row[0] for row in load_gz(f)["loc"].values() if row[0] in files)
            for name in extra-observed:
                totals[category(name)]["extra_application_x86"]+=1
    if "coverage" in registered:
        import csv
        with (root/"results/coverage/line-coverage.csv").open() as f:
            for row in csv.DictReader(f):
                v=totals[category(row["path"])]
                for key in columns[-4:]:
                    v[key]+=int(row[key])
    combined=root/"results/hardware/line-union.csv"
    if combined.is_file():
        import csv
        cols={"device_work":"device_lines","boot_and_setup":"startup_lines","union":"unique_lines"}
        columns.extend(cols.values())
        with combined.open() as f:
            for row in csv.DictReader(f):
                for attr,col in cols.items():
                    totals[category(row["path"])][col]+=int(row[attr])
    return [dict(group=group,**{key:row[key] for key in columns}) for group,row in sorted(totals.items())]


def extra_tables(root,ids,stats_by_id,jobs,records):
    sections=defaultdict(list)
    sections["source-reach"]=reach(root,ids)
    for e in records:
        key=e["build"]
        dep=root/"dependencies"/(key+".json")
        if dep.exists():
            snap=read(dep)
            if snap["image"]!=e["update"]["image"]:
                raise ValueError("different dependency record")
            proof=root/"analysis/rebuilds"/(key+".json")
            sections["kbuild"].append(dict(**snap,identical_relink=proof.exists()))
        associations=root/"analysis/locations"/(key+".json")
        if associations.exists():
            item=read(associations)
            if item["ledger"]!=e["hash"]:
                raise ValueError("different location predictor")
            for subset,scores in item["scores"].items():
                sections["location-prediction"].append(dict(build=key,subset=subset,
                    **scores,ambiguous_records_total=item["duplicate_records"],
                    missing_labels_total=item["no_target"],learned_identities=item["identities_after"]))
        novel=root/"analysis/neighbors"/(key+".json")
        if novel.exists():
            item=read(novel)
            if item["ledger"]!=e["hash"]:
                raise ValueError("different model for first-seen names")
            for subset,scores in item["scores"].items():
                sections["new-locations"].append(dict(build=key,subset=subset,**scores))
            evidence=read(root/"analysis/reliability"/(key+".json"))
            if evidence["ledger"]!=item["ledger"]:
                raise ValueError("different prior results")
            sections["location-filter"].append({k:v for k,v in evidence.items() if not isinstance(v,dict)})
        receipt=root/"results/hardware/validation"/(key+".json")
        if receipt.is_file():
            item=read(receipt)
            if item["image"]!=e["update"]["image"]:
                raise ValueError("device check for a different build")
            sections["device-checks"].append(dict(build=key,**item["checks"],log_hash=item["trace"]))
        if key not in stats_by_id:
            continue
        s=stats_by_id[key]
        plan=root/"models"/key/"plan.json"
        if plan.is_file():
            sections["probe-costs"].append(budget(root,key,e["update"]["parent"],s,read(plan)))
        if s["paired"]:
            sections["contributions"].extend(distribution(key,jobs,s))
        recorded=root/"analysis"/key/"history.json"
        if recorded.is_file():
            h=read(recorded)
            if h["ledger"]!=e["hash"]:
                raise ValueError("unmatched history")
            scores=h["scores"]
            sections["prior-errors"].append(dict(build=key,stage="prior" if h["frozen_before_counts"] else "replay",
                 earlier_builds=len(h["prior"]["history"]),support=h["prior"]["support"],
                 donors=" ".join(r["build"] for r in h["prior"]["history"] if r["coefficient"]>.0001),
                 prior_mae_pp=scores["before"]["mae_pp"],zero_mae_pp=scores["before"]["zero_mae_pp"],
                 prior_and_probes_mae_pp=scores.get("early",{}).get("mae_pp",""),
                 probes_alone_mae_pp=s.get("early",{}).get("mae_pp","")))
        extra=root/"results/applications"/key/"scores.json"
        if extra.is_file():
            result=read(extra)
            f=read(root/"models/applications"/key/"forecast.json")
            if f["ledger"]!=e["hash"] or result["forecast"]!=tag(f):
                raise ValueError("different model in application study")
            for name,a in result["cases"].items():
                sections["applications"].append(dict(build=key,job=name,title=a["title"],pairs=result["pairs"],
                    predicted_kernel_pct=-a["predicted_pp"],measured_kernel_pct=-a["change_pp"],
                    combined_pct=-a["combined_pp"],lowest_pct=-a["max_pp"],highest_pct=-a["min_pp"],
                    fewer=a["lower_count"],error_pp=a["mae_pp"],flags=" / ".join(a["flags"]),check=a["check"]))
                for i,(b,c) in enumerate(zip(a["before"],a["after"]),1):
                    sections["application-pairs"].append(dict(build=key,job=name,pair=i,base=b,change=c,
                                                               cost_change_pct=rfloat(100*(c/b-1))))
    return sections
