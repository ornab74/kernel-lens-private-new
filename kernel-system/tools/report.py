#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Build the human-facing tables. Every displayed change is a change in cost."""
import argparse
import csv
from collections import defaultdict
from pathlib import Path
import json
from surface import ROOT, read, digest, load_gz, tag
from learn import ledger
from run import cases
from summarize import extra_tables

def fmt(value,n=2):
    signed=-value
    if abs(signed)<.5*10**-n: return "0."+"0"*n+"%"
    return f"{signed:+.{n}f}%"

def table_probes(root,parts,table):
    d=read(root/"results/source-probes.json")
    t=d["calibration"]
    labels={"learned":"Learned yield","most_unresolved":"Most unresolved names","uniform":"Stable hash sample"}
    parts+=["## How much can one compiler request resolve?","",
            "The model chooses a module for preprocessing. Linux Kbuild expands its macros and included files without starting a guest. The lookup follows GCC source markers, requires a unique definition or alias in the recorded inputs, and saves its proposed locations before reading the debug labels. The objective counts correct function assignments outside the primary C file. One unit pays for one object, irrespective of its size.","",
            f"On {t['units']} x86-64 training objects there were {t['attempted']:,} names left over after a direct source search. {t['unlabelled']:,} lacked unique debug labels. The probes matched {t['correct']:,} files and {t['line_exact']:,} exact entry lines among {t['scorable']:,} scorable names. This set trained the selector.","",
            f"We froze the [selector](models/source-probes/before-armplus.json) before building the wider Arm64 kernel. Of {d['single_object']:,} new single-object modules, {d['eligible']:,} had unresolved names. The three lists overlap. Their union needed {d['requested']} probes. The budgets count requests, so the table does not measure time saved.",""]
    table(["Requests","Order","New correct assignments outside primary file","All correct files","Wrong files","Withheld","No unique label","Exact entry lines"],
          [[str(c["budget"]),labels[c["method"]],str(c["correct_external"]),str(c["correct"]),str(c["wrong"]),
            str(c["withheld"]),str(c["unlabelled"]),str(c["line_exact"])]
           for c in sorted(d["curves"],key=lambda r:r["budget"])])
    top=max(c["budget"] for c in d["curves"])
    final={c["method"]:c for c in d["curves"] if c["budget"]==top}
    best=max(r["correct_external"] for r in final.values())
    winners=" and ".join(labels[k] for k,r in final.items() if r["correct_external"]==best)
    parts+=[f"At {top} requests the highest yield was {best:,} for {winners}. Counts refer to function and module pairs. They are not a count of distinct files. A file agreement does not guarantee a line agreement. A different Arm64 build can share source code with a training driver. The result applies to this release and these configurations.","",
            "After scoring, the [updated model](models/source-probes/after-armplus.json) incorporated the union of the observed Arm64 requests once. Its future performance has not been measured. [Curves](results/source-probes.csv) · [Examples and totals](results/source-probes.json) · [Retained compiler output](analysis/source-probes/)",""]
    if d["examples"]:
        table(["Example module","Function","Primary file","Verified entry","Proposed line"],
              [[r["module"],r["symbol"],r["primary"],r["path"]+"#"+str(r["line"]),str(r["proposed"]["line"])]
               for r in d["examples"][:4]])


def csvfile(path,rows):
    if not rows:return
    with path.open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

def name(root,k,spec):
    return {"base":"Original Linux","coverage":"Instrumented Linux"}.get(k,spec.get("title",k))

def report(root):
    rows=ledger(root)
    out=root/"results"
    specs=read(root/"config/actions.json")
    jobs={r["id"]:r for r in cases()}
    overview,workloads,forecasts,pairs,regions,physical=[],[],[],[],[],[]
    stats={}
    primary={}
    roll={}
    ids=[r["build"] for r in rows]
    for row in rows:
        k=row["build"]
        role=row["update"]["role"]
        b=read(root/"builds"/k/"build.json")
        arch=b.get("arch","x86_64")
        summary=out/k/"outcomes.json"
        spec=specs.get(k,{})
        title=name(root,k,spec)
        tests=row["update"]["tests"]
        trace=out/k/"coverage.json"
        c=read(trace) if trace.is_file() else {}
        for subsystem,s in sorted(c.get("by_subsystem",{}).items()):
            regions.append(dict(architecture=arch,build=k,subsystem=subsystem,**s))
        measured=summary.exists()
        st=read(summary) if measured else {}
        reference=role=="baseline"
        if measured:stats[k]=st
        comp=not reference and measured
        line=dict(architecture=arch,build=k,title=title,role=role,
                  reference=row["update"].get("parent",""),sha256=b["image"],
                  kernel_bytes=b["image_bytes"],text_bytes=b["text_bytes"],function_entries=b["functions"],mapped=b["mapped"],
                  function_size_sum=sum(r[3] for r in load_gz(root/"builds"/k/"index.json.gz")["symbols"] if not r[5]),
                  compiled_objects=b["objects"],modules=len(b["modules"]),
                  trace_names=c.get("seen_names",""),trace_files=c.get("mapped_files",""),
                  top_suites=len(tests["suites"]),passed=tests["leaves_passed"],skipped=len(tests["skipped"]),
                  repeats=st.get("repeats",""),paired=st.get("paired",""),
                  kernel_change_pct=-st["all"]["change_pp"] if comp else "",
                  kernel_user_change_pct=-st["kernel_plus_user"]["change_pp"] if comp else "",
                  non_monitor_change_pct=-st["non_monitor"]["change_pp"] if comp else "",
                  training_change_pct=-st["train"]["change_pp"] if comp else "",
                  primary_median_pct=-st["primary_median_pp"] if "primary_median_pp" in st else "",
                  passed_training_screen=st.get("gate",""),ledger=row["hash"])
        overview.append(line)
        if not comp: continue
        if st.get("paired"):
            primary[k]=dict(arch=arch,tag=row["hash"],title=title)
        for j,r in st["workloads"].items():
            pre=st.get("early") or st.get("forecast")
            err=pre["forecasts"].get(j) if pre else None
            workloads.append(dict(architecture=arch,build=k,id=j,title=jobs[j]["title"],
                     group=jobs[j]["group"],split=jobs[j]["split"],paired=st["paired"],
                     base_median=r["before"],subject_median=r["after"],cost_change_pct=-r["change_pp"],
                     min_cost_change_pct=-r["max_pp"],max_cost_change_pct=-r["min_pp"],
                     fewer_comparisons=r["lower_count"],comparisons=len(r["runs"]),
                     original_noise_estimate_pp=r["noise_pp"],
                     holdout_forecast_pct=-err["predicted_pp"] if err else "",
                     absolute_error_pp=round(abs(err["predicted_pp"]-err["actual_pp"]),9) if err else ""))
            if st["paired"]:
                for pair,(old,new,v) in enumerate(zip(r["base"],r["candidate"],r["runs"]),1):
                    pairs.append(dict(architecture=arch,build=k,id=j,pair=pair,
                                      base_events=old,subject_events=new,cost_change_pct=-v))
        for label in ("forecast","early","training","additive"):
            if label not in st:continue
            fit=st[label]
            for j,r in fit["forecasts"].items():
                forecasts.append(dict(architecture=arch,build=k,fit=label,id=j,
                         predicted_cost_change_pct=-r["predicted_pp"],actual_cost_change_pct=-r["actual_pp"],
                         absolute_error_pp=round(abs(r["predicted_pp"]-r["actual_pp"]),9)))
    ext=out/"exporter/scores.json"
    extra=read(ext) if ext.is_file() else None
    for key in ids:
        file=ext if key=="stack" else out/"exporter"/key/"scores.json"
        if not file.is_file():
            continue
        service=read(file)
        for n,r in service["cases"].items():
            physical.append(dict(build=key,id=n,title=r["title"],requests=r["requests"],pairs=service["pairs"],
                     predicted_kernel_pct=-r["predicted_pp"],measured_kernel_pct=-r["change_pp"],
                     combined_pct=-r["combined_pp"],low_pct=-r["max_pp"],high_pct=-r["min_pp"],
                     first35_pct=-r["main_only_pp"] if "main_only_pp" in r else "",
                     fewer_pairs=r["lower_count"],error_pp=r["mae_pp"],closest_training_job=r["nearest"]))
    for file,values in (("builds",overview),("workloads",workloads),("forecasts",forecasts),
                        ("raw-pairs",pairs),("subsystems",regions),("prometheus",physical)):
        csvfile(out/(file+".csv"),values)
    from budget import evaluate as replay_budgets
    curves=replay_budgets(root)
    supplement=extra_tables(root,ids,stats,jobs,rows)
    if (root/"models/module-fit/policy.json").exists():
        import module_fit
        supplement["module-ranking"]=list(module_fit.table(module_fit.review(root,rows)))
    if (root/"models/localizer/policy.json").exists():
        import localizer
        docs=localizer.validate(root,rows)
        supplement["source-ranking"]=list(localizer.table(docs))
        supplement["ranking-fit"]=[dict(build=d["build"],training_before=d["candidates_before"],
            added=d["added"],training_after=d["distinct"],inputs=d["active"],ledger=d["ledger"],
            proposals=d["predictions"],**dict(zip(localizer.FEATURES,
            [v/localizer.SCALE for v in d["weights_after"]]))) for d in docs]
    if (root/"models/review/policy.json").is_file():
        import review_order
        supplement["source-review"]=list(review_order.table(review_order.summary(root,rows)))
    import line_panel
    if line_panel.ready(root,rows):
        line_docs=line_panel.review(root,rows)
        supplement["line-transfer"]=list(line_panel.table(line_docs))
        supplement["line-examples"]=list(line_panel.examples(root,line_docs))
        supplement["line-weights"]=[dict(build=k,examples=d["after"]["total_comparisons"],
            **dict(zip(line_panel.TERMS,d["after"]["weights"],strict=True))) for k,d in line_docs.items()]
    from check_recipe import review as recipes
    rebuilt=recipes(root,rows)
    if rebuilt:
        supplement["clean-rebuilds"]=rebuilt
    from wide_replay import review as recheck_variants
    continued=recheck_variants(root,rows)
    if continued:
        supplement["incremental-rebuilds"]=[dict(build=r["key"],starting=r["starting"],
                image=r["after"]["image"],elf=r["after"]["elf"],module_set=r["after"]["modules"],
                count=r["after"]["count"],log=r["log"],proof=tag(r)) for r in continued]
    from filejobs import review as file_jobs
    supplement["file-jobs"]=file_jobs(rows,root)
    from footprint import review as release_matrix
    supplement["tree"]=release_matrix(rows,root)
    from residuals import review as bands
    supplement["error-bands"],supplement["band-cases"]=bands(rows,root)
    from boundaries import review as audit_intervals
    supplement["interval-checks"],checked=audit_intervals(root)
    from comparisons import prepare
    matched=prepare(root,rows,supplement["interval-checks"])
    if "tuned" in stats and "components" in stats["tuned"]:
        from components import table as controls_table
        control=read(out/"tuned/components.json")
        if next(e for e in rows if e["build"]=="tuned")["update"]["components"]!=tag(control):
            raise ValueError("mismatched controls")
        supplement["component-pairs"]=list(controls_table(control))
        supplement["interaction"]=[dict(job=k,median_extra_cost_pp=v["median"],minimum_pp=v["minimum"],
                                         maximum_pp=v["maximum"],**{"group_"+str(i+1):x for i,x in enumerate(v["values"])})
                                     for k,v in control["interaction_cost_pp"].items()]
    import storage
    filesystems=storage.review(root,rows)
    for doc in filesystems:
        sample=dict(build=doc["build"],filesystem=doc["kind"],modules=" ".join(r["name"] for r in doc["drivers"]),
                    mode="read/write" if doc["writable"] else "read-only",functions=doc["functions"],
                    paths=doc["paths"],calls=doc["calls"],git_tree=doc["tree"],files=doc["files"],
                    sqlite_sum=doc["wal"] or "",serial_sha256=doc["serial"])
        supplement.setdefault("filesystems",[]).append(sample)
        for short,loc in doc["traces"].items():
            supplement.setdefault("filesystem-calls",[]).append(dict(build=doc["build"],filesystem=doc["kind"],
                displayed=short,function=loc["name"],module=loc["module"],path=loc["path"],line=loc["line"],calls=loc["calls"]))
    modules={}
    for record in rows:
        if record["update"].get("loadable"):
            key=record["build"]
            doc=read(out/"loadable"/(key+".json"))
            if record["update"]["loadable"]!=tag(doc) or doc["image"]!=record["update"]["image"]:
                raise ValueError("unregistered module trace")
            modules[key]=doc
            for displayed,info in doc["functions"].items():
                supplement.setdefault("module-traces",[]).append(dict(build=key,module=doc["loaded"][info["driver"]],
                    displayed=displayed,function=info["name"],path=info["path"],line=info["line"],calls=info["calls"]))
    supplement["four-job-replay"]=[r for r in curves if r["jobs"]==4]
    for file,values in supplement.items():
        csvfile(out/(file+".csv"),values)
    all_runs=sorted((root/"logs").glob("**/trial.json"))
    modes=defaultdict(int)
    if filesystems:
        modes["storage"]=len(filesystems)
    if modules:
        modes["modules"]=len(modules)
    if "broadbase" in ids:
        from schema_probe import KEYS as schema_keys,receipt as schema_record
        for row in rows:
            key=row["build"]
            if key in schema_keys[1:] and schema_record(key,root)[0]!=row["update"]["proc_schema"]:
                raise ValueError("different configuration probe "+key)
        modes["schema"]=len(set(ids)&set(schema_keys))
    nchecks=0
    accepted={r["update"]["image"] for r in rows}
    for path in all_runs:
        row=read(path)
        if row["image"] not in accepted:
            continue
        modes[row["mode"]]+=1
        nchecks+=len(row.get("cases",{}))
    roll=dict(ledger=rows[-1]["hash"],registered=ids,builds=overview,completed_boots=sum(modes.values()),boundaries=checked,
              matched=tag(matched),by_mode=modes,job_intervals=nchecks,primary=primary,probes=supplement.get("probe-costs",[]))
    (out/"summary.json").write_text(json.dumps(roll,indent=2,sort_keys=True)+"\n")
    article(root,roll,stats,jobs,extra,supplement)
    from scorecard import publish
    publish(root)
    print("Report",len(overview),"builds,",sum(modes.values()),"completed boots,",nchecks,"intervals")

def article(root,roll,stats,jobs,extra,supplement):
    out=root/"results"
    parts=["# Linux workload results","",
           "The kernel and application tables show instruction cost in QEMU. **Negative values mean fewer events.** Sections labeled native report CPU time for extracted helpers. None of these measurements establishes production latency.",""]
    def table(head,values):
        parts.append("| "+" | ".join(head)+" |")
        parts.append("|"+"|".join("---" for _ in head)+"|")
        parts.extend("| "+" | ".join(map(str,r))+" |" for r in values)
        parts.append("")
    matched=read(out/"comparisons.json")
    if tag(matched)!=roll["matched"]:
        raise ValueError("comparison results changed")
    if matched["comparisons"]:
        parts+=["## Matched workload comparisons","",
                "[Explore the workload results](Workload-Results.html) to inspect individual pairs and compare predictions with measured costs.","",
                "Each row compares fresh guests with the same configuration and inputs on both sides. The median, range and number of reductions use group totals. The last cost column includes userspace.",""]
        labels={"stack":"Three edits","armstack":"Three edits on Arm64","armplusstack":"Three edits on wider Arm64","rvstack":"Three edits on RISC-V","broadstack":"Three edits with extra drivers",
                "broadopt":"Edits and compiler with extra drivers",
                "locality":"Compiler only","tuned":"Edits and compiler","adapted":"Refreshed compiler profiles",
                "plainopt":"Edits and compiler without entry tracing",
                "digits":"Single digit","pairwrite":"Paired store","reportpair":"Paired store with reporting edits"}
        for panel in ("standard","applications","exporter","postgres","formatters","substitution","collectors"):
            if panel not in matched["panels"]:
                continue
            title=matched["panels"][panel]
            values=[]
            for d in matched["comparisons"]:
                if d["panel"]!=panel:
                    continue
                a=d["estimates"]["kernel"]
                b=d["estimates"]["total"]
                values.append([labels[d["build"]],d["build"]+" / "+d["reference"],
                       fmt(-a["cost_pct"],3),fmt(-a["low_pct"],3)+" to "+fmt(-a["high_pct"],3),
                       f"{a['lower']}/{d['pairs']}",fmt(-b["cost_pct"],3),f"{b['lower']}/{d['pairs']}"])
            if values:
                parts+=["### "+title,""]
                table(["Treatment","Build / reference","Kernel","Kernel range","Fewer","With userspace","Fewer"],values)
        if {x["panel"] for x in matched["comparisons"] if x["build"]=="broadopt" and x["reference"]=="broadbase"}=={"standard","applications","postgres","exporter"}:
            from wide_summary import report as report_wide
            report_wide(root,parts)
        for d in matched["directions"]:
            if d["metric"]=="kernel" and d["panel"]=="standard":
                parts+=[f"**{d['title']}** had lower median kernel counts on {len(d['lower'])} of {d['size']} jobs across all of {', '.join(d['builds'])}. On {len(d['higher'])} jobs the median rose across these builds. The other {len(d['mixed'])} jobs varied in direction or tied. These signs include changes close to zero.",""]
        parts+=["The compiler-only main comparison uses the repeated control in the combined experiment. The initial compiler screening estimate is listed separately. The PostgreSQL and combined experiments reuse controls within groups. Treat those rows as related. Raw counts from different configurations are never added together. [Matched effects](results/matched-effects.csv) show each job. [Measured intervals](results/instruction-counts.csv) include raw counts and log paths.",""]
    if "stack" in stats:
        s=stats["stack"]
        initial=("mib","digits","smaps","batch","filemap")
        members=", ".join(s["members"])
        span=s["non_monitor"]
        spread=" Observations fell on both sides of zero." if span["min_pp"]<0<span["max_pp"] else ""
        parts+=["## Selected x86-64 source changes","",
                f"The selected kernel combined {members}. Across {s['repeats']} matched pairs the median cost change was **{fmt(s['all']['change_pp'])}**. Counting guest userspace too, it was **{fmt(s['kernel_plus_user']['change_pp'])}**. Outside monitoring and system utilities the median was {fmt(s['non_monitor']['change_pp'],3)}.{spread}","",
                "A pair uses a new guest for each kernel, with the same application inputs and a clean disk snapshot. The ranges below show the minimum and maximum observed in these pairs.",""]
        table(["Panel","Median","Minimum","Maximum","Pairs with fewer events"],
              [[label,fmt(s[g]["change_pp"],3),fmt(s[g]["max_pp"],3),fmt(s[g]["min_pp"],3),
                f"{sum(x>0 for x in s[g]['runs'])}/{s['repeats']}"] for g,label in
               (("all","All 35 jobs"),("kernel_plus_user","Kernel plus userspace"),
                ("non_monitor","21 jobs outside reporting"),("train","25 training jobs"),("holdout","10 held-out jobs"))])
        lo=sorted(s["workloads"],key=lambda n:s["workloads"][n]["change_pp"])[0]
        parts+=[f"The largest median increase was {fmt(s['workloads'][lo]['change_pp'])} for {jobs[lo]['title']}. "+
                ("Jobs over the 2% review threshold include "+", ".join(s["review"])+"." if s["review"] else
                 "No median increase crossed the 2% review threshold."),
                "",f"The original training set determined which changes were combined. The selection retained {len(s['members'])} of the {len(initial)} initial source candidates. The remaining experiments use separate comparisons.",""]
    parts+=["## Independent changes","",
            "Each row compares with the original x86-64 kernel. The first five source screens used the same original runs. Read the combined result above for the separate fresh-pair confirmation.",""]
    table(["Experiment","Primary training median","Training panel","All jobs","Outside reporting","Qualified"],
          [[r["title"],fmt(-r["primary_median_pct"]),fmt(-r["training_change_pct"]),
            fmt(-r["kernel_change_pct"]),fmt(-r["non_monitor_change_pct"]),
            "Yes" if r["passed_training_screen"] else "No"] for r in roll["builds"] if r["role"]=="single"])
    for key in roll["registered"]:
        interrupted=root/"results"/key/"startup.json"
        if interrupted.exists():
            event=read(interrupted)
            parts+=[f"**{key} startup check.** The first two-CPU audit stopped producing serial output before guest initialization. We stopped it after {event['seconds']} host seconds and retained the [serial log]({event['serial']}). An independent boot of the same image with the same inputs completed all workload checks and verified the swap readback. The cause of the stall is unresolved. The stalled boot supplied no workload counts. This change did not advance to the selected kernel.",""]
    objects=root/"results/tuned/object-control.json"
    if "tuned" in roll["registered"] and objects.is_file():
        c=read(objects)
        n=c["counts"]
        parts+=["## Which object files changed?","",
                f"We compared all {c['objects']:,} source-linked object files in the combined build with its {c['control']} compiler control. {n['identical']:,} matched byte for byte. Another {n['debug_only']:,} matched after removing debug information from temporary copies. The GCC adapter records source paths for reproducible builds and appears in compiler metadata.","",
                f"The remaining differences involved {n['edited']} objects from edited files, {n['boot']} boot objects and {n['other']} other objects. The [object comparison](results/tuned/object-control.json) names them. This comparison is separate from the comparison of unmodified kernel images and modules.",""]
    if "tuned" in stats:
        s=stats["tuned"]
        names=", ".join(s["members"])
        parts+=["## Follow-up combination","",
                f"Training selected {names}. Its {s['repeats']} fresh x86-64 pairs gave a median kernel cost change of **{fmt(s['all']['change_pp'])}**, with {fmt(s['non_monitor']['change_pp'])} outside reporting and {fmt(s['kernel_plus_user']['change_pp'])} including userspace. The two combinations each have their own comparison with the original kernel.",""]
        if s["review"]:
            parts+=["Workloads that crossed the review threshold were "+", ".join(s["review"])+".",""]
    if "tuned" in stats and "components" in stats["tuned"]:
        s=stats["tuned"]
        parts+=["### How much did the source changes add?","",
                f"The same {s['repeats']} groups include fresh original, compiler-only and combined kernels. The combined build excludes pre-edit profiles for the modified files. The difference from compiler-only therefore includes both the source edits and the effect of withholding those profiles.",""]
        table(["Reference","Compared build","Kernel","Outside reporting","With userspace","Kernel range"],
              [[v["reference"],v["build"],fmt(v["all"]["change_pp"],3),fmt(v["non_monitor"]["change_pp"],3),
                fmt(v["kernel_plus_user"]["change_pp"],3),fmt(v["all"]["max_pp"],3)+" to "+fmt(v["all"]["min_pp"],3)]
               for v in s["components"].values()])
        parts+=["Each row is a direct comparison between two kernels in the same groups. The [individual counts](results/tuned/components.json) and [per-group cost changes](results/component-pairs.csv) preserve both comparisons and dispersion.",""]
        if s["interactions"]:
            raw=s["interactions"]["all"]
            parts+=[f"The source-only build in each group has exactly the same edited source. The excess cost over the sum of the two separate effects was **{raw['median']:+.3f} percentage points** of the original kernel cost, with a range of {raw['minimum']:+.3f} to {raw['maximum']:+.3f}. Positive values mean fewer savings than a simple sum predicts. We compute the [interaction](results/interaction.csv) from counts within each group before taking the median.",""]
    if "adapted" in stats:
        s=stats["adapted"]
        r=s["refresh"]
        units=read(root/"results/adapted/refresh.json")
        parts+=["## Retraining after the source edits","",
                f"The first combination suppressed pre-edit feedback for changed files. A fresh instrumented build repeated the 25 training jobs on the new source. GCC then used the matching branch profiles for {len(units['units'])} edited objects. For {units['untouched']:,} other source-linked objects the SHA-256 digests matched. The build also regenerated {len(units['regenerated'])} objects with changed [boot offsets](results/adapted/boot-offsets.json).","",
                "Each trial started three new guests with matching inputs. The refreshed kernel has one measurement in each group. That same observation is compared with each reference in this table.",""]
        table(["Reference","Groups","Kernel","Outside reporting","With userspace","Kernel range"],
              [[title,t["repeats"],fmt(t["all"]["change_pp"],3),fmt(t["non_monitor"]["change_pp"],3),
                fmt(t["kernel_plus_user"]["change_pp"],3),fmt(t["all"]["max_pp"],3)+" to "+fmt(t["all"]["min_pp"],3)]
               for title,t in [("Original kernel",s),("First combination in the same group",r)]])
        parts+=["The second row isolates the added value of refreshing the changed code. Small changes may fall within run-to-run variation. The [paired comparisons](results/adapted/paired-refresh.json) include every job in each group.",""]
    if "plainopt" in stats:
        s=stats["plainopt"]
        flags=read(root/"results/plainopt/entry-flags.json")
        flags_base=read(root/"results/plainbase/entry-flags.json")
        compiler=read(root/"results/plainopt/compiler.json")
        mask=root/"results/plainopt/inline.json"
        if mask.is_file():
            inline=read(mask)
            detail=f" The inlining adjustment was accepted for {inline['accepted']} of {len(inline['units'])} targets."
        else:
            detail=""
        parts+=["## Control without function-entry tracing","",
                "Removing function-entry tracing can change the instruction cost of a function call. Both control builds have CONFIG_FUNCTION_TRACER disabled. Their [configuration changes](review/entry-config.diff) include dependent options. Their measurements use the same guest programs and the same counter as the main comparison.","",
                f"The test repeated the follow-up combination with the original training profiles. GCC accepted feedback in {compiler['applied']:,} objects and used its fallback for {compiler['fallback']:,}.{detail} The Kbuild checks found no function-entry instrumentation flags in the {len(flags_base['commands']):,} reference and {len(flags['commands']):,} changed C compilation commands. The residual model uses the original traced kernel for call features. These control kernels have no function profiles of their own.",""]
        table(["Panel","Kernel or total","Range","Pairs with fewer events"],
              [[label,fmt(s[n]["change_pp"],3),fmt(s[n]["max_pp"],3)+" to "+fmt(s[n]["min_pp"],3),
                f"{sum(t>0 for t in s[n]['runs'])}/{s['repeats']}"]
                for n,label in [("all","All 35 jobs"),("non_monitor","21 outside reporting"),("kernel_plus_user","Including userspace")]])
        parts+=["A configuration change also changes compiler output and layout. This comparison cannot attribute a difference to a single instruction or estimate a speedup on physical hardware.",""]
    for suite,headline in (("applications","Development, storage and service jobs"),("exporter","Node Exporter"),("postgres","PostgreSQL")):
        path=root/"results/entry-apps"/(suite+".json")
        if "plainopt" not in stats or not path.exists():
            continue
        doc=read(path)
        if doc["image"]!=read(root/"builds/plainopt/build.json")["image"]:
            raise ValueError("different no-entry workload image")
        a=doc["all"]
        parts+=["### "+headline+" without function-entry tracing","",
                f"On {doc['pairs']} new pairs against the matched no-tracing reference, median kernel cost changed by **{fmt(a['change_pp'])}**. Including userspace, the change was **{fmt(a['combined_pp'])}**. {a['lower_count']} pairs used fewer kernel events.","",
                f"The model started with the effects already observed in the traced configuration. It used that configuration’s fixed weights to transfer the differences observed on {doc['trained']} earlier jobs. No function profiles came from the two control builds.",""]
        table(["Workload","Traced effect","Forecast","Kernel","Including userspace","Pairs lower"],
              [[r["title"],fmt(r["teacher_pp"]),fmt(r["predicted_pp"]),fmt(r["change_pp"]),
                fmt(r["combined_pp"]),f"{r['lower_count']}/{doc['pairs']}"] for r in doc["cases"].values()])
        parts+=[f"Forecast error averaged {doc['mae_pp']:.3f} percentage points. Reusing the traced effect alone gave {doc['teacher_mae_pp']:.3f} points and predicting zero gave {doc['zero_mae_pp']:.3f}. The new observations entered the model after scoring. [Pair data](results/entry-apps/{suite}.json).",""]
    if supplement.get("contributions"):
        parts+=["## Where the change came from","",
                "The reporting group contains 14 statistics and utility jobs. The other group contains 21 jobs. Each contribution is a mean change in percentage points of the entire panel. The two contributions add to the mean cost change. The last column drops one entire pair at a time and recalculates the median for the group.",""]
        table(["Build","Group","Original share","Contribution","Median within group","Leave-one-pair-out range"],
              [[r["build"],r["group"],f"{r['baseline_share_pct']:.2f}%",f"{r['mean_contribution_pp']:+.3f} pp",
                f"{r['median_kernel_cost_pct']:+.3f}%",f"{r['leave_one_pair_out_min_pct']:+.3f}% to {r['leave_one_pair_out_max_pct']:+.3f}%"]
               for r in supplement["contributions"] if r["group"] in ("reporting","other","all")])
    parts+=["## Prediction accuracy","",
            "The unit is a percentage point of mean absolute error over the ten held-out jobs. Lower values are better. The no-change estimate is scored against the same outcomes. An early model uses the active probe jobs. The combination uses earlier training fits and the measured change in call rates.",""]
    errors=[]
    for b in roll["builds"]:
        s=stats.get(b["build"],{})
        model=s.get("early") or s.get("forecast")
        if not model:continue
        plan=root/"models"/b["build"]/"plan.json"
        number=len(read(plan)["selected"]) if plan.exists() else "Transfer"
        errors.append([b["title"],number,f"{model['mae_pp']:.3f}",
                      f"{s['training']['mae_pp']:.3f}" if "training" in s else "—",
                      f"{model['zero_mae_pp']:.3f}"])
    table(["Build","Probes","Early or transferred","25 jobs","No change"],errors)
    if "stack" in stats:
        s=stats["stack"]
        parts += [f"For the combined build, including the network-to-decimal interaction gave {s['forecast']['mae_pp']:.3f} points of error. A simple sum of the independent forecasts gave {s['additive']['mae_pp']:.3f} points. The fallback prediction of no change gave {s['forecast']['zero_mae_pp']:.3f} points. The training and application selection favor reporting work, so these numbers should not be extrapolated to arbitrary systems.",""]
    if supplement.get("probe-costs"):
        parts+=["## Cost of the first prediction","",
                "The active selector chose up to four jobs per change. The share compares measured kernel plus userspace events in the probe pair with a typical full 35-job pair. It excludes boot, setup, the no-op control, profiling and validation. All full runs still took place to score predictions and verify behavior.",""]
        table(["Build","Initial jobs","Pair share","Early error","No-change error"],
              [[r["build"],r["selected"],f"{r['fraction_pct']:.2f}%",f"{r['early_mae_pp']:.3f} pp",f"{r['zero_mae_pp']:.3f} pp"] for r in supplement["probe-costs"]])
    if supplement.get("prior-errors"):
        parts+=["## Reusing earlier changes","",
                "The history model matches compiled function size transitions observed in the original training traces. A replay is a retrospective calculation. A prior was saved before the performance counts of that revision. A zero estimate is used when no earlier build matches. This model is evaluated separately from the original combination and interaction model.",""]
        table(["Build","Stage","Matching earlier changes","Initial error","After probes","Probes alone"],
              [[r["build"],r["stage"],r["donors"] or "None",f"{r['prior_mae_pp']:.3f} pp",
                f"{r['prior_and_probes_mae_pp']:.3f} pp" if r["prior_and_probes_mae_pp"]!="" else "—",
                f"{r['probes_alone_mae_pp']:.3f} pp" if r["probes_alone_mae_pp"]!="" else "—"]
               for r in supplement["prior-errors"]])
    if extra:
        parts+=["## Prometheus Node Exporter","",
                f"The model saw the service’s baseline calls and instruction counts before making these forecasts. These three jobs are outside the main panel. Each result is the median over {extra['pairs']} fresh x86-64 pairs. The service and HTTP client run on the same guest. The all-events column includes both applications.",""]
        table(["Mode","Scrapes per run","Forecast","Kernel","All events","Kernel range"],
              [[r["title"],r["requests"],fmt(r["predicted_pp"]),fmt(r["change_pp"]),
                fmt(r["combined_pp"]),fmt(r["max_pp"])+" to "+fmt(r["min_pp"])] for r in extra["cases"].values()])
        parts+=[f"The three forecast errors averaged {extra['mae_pp']:.3f} points. Predicting no change gave {extra['zero_mae_pp']:.3f} points. Three scrape modes in one service provide limited evidence about other services.",""]
    for key in roll["registered"]:
        service_file=root/"results/exporter"/key/"scores.json"
        if service_file.is_file():
            obs=read(service_file)
            parts+=["## Node Exporter on "+key,"",
                f"Before collecting changed-kernel data for these jobs, the model learned seven more application results. The table compares its first 35 labels with the updated {obs['trained']}-label model on the same three scrape modes. Each mode used {obs['pairs']} fresh pairs. The original x86-64 service traces were available to both fits.",""]
            table(["Collectors","First 35","After apps","Kernel","All events","Kernel range","Fewer"],
                  [[r["title"],fmt(r["main_only_pp"]),fmt(r["predicted_pp"]),fmt(r["change_pp"]),
                    fmt(r["combined_pp"]),fmt(r["max_pp"])+" to "+fmt(r["min_pp"]),
                    f"{r['lower_count']}/{obs['pairs']}"] for r in obs["cases"].values()])
            parts+=[f"Mean absolute error changed from {obs['main_only_mae_pp']:.3f} to {obs['mae_pp']:.3f} percentage points. A zero prediction gave {obs['zero_mae_pp']:.3f}. The service labels entered the next fit only after scoring.",""]
        file=root/"results/applications"/key/"scores.json"
        if not file.exists():
            continue
        x=read(file)
        parts+=["## Further application tests for "+key,"",
                f"Across {x['pairs']} fresh pairs, the median aggregate kernel change was {fmt(x['all']['change_pp'])}. Including userspace it was {fmt(x['combined']['change_pp'])}. These seven jobs had separate original-kernel profiles. All new measurements stayed out of the prediction model until after scoring.",""]
        table(["Job","Forecast","Kernel","All events","Kernel range","Fewer"],
              [[v["title"],fmt(v["predicted_pp"]),fmt(v["change_pp"]),fmt(v["combined_pp"]),
                fmt(v["max_pp"])+" to "+fmt(v["min_pp"]),f"{v['lower_count']}/{x['pairs']}"] for v in x["cases"].values()])
        parts+=[f"Mean prediction error was {x['mae_pp']:.3f} percentage points. The zero-change reference gave {x['zero_mae_pp']:.3f}. A difference in counts can reflect guest scheduling, asynchronous work and run order. See the checked outputs in [applications.csv](results/applications.csv).",""]
        if x["review"]:
            parts+=["Jobs above the 2% review threshold were "+", ".join(x["review"])+".",""]
    if (out/"postgres/panel.json").is_file():
        pg=read(out/"postgres/panel.json")
        from pguser import JOBS as SQL
        results={key:read(out/"postgres"/key/"scores.json") for key in pg["builds"][1:]}
        if pg["scores"]!={key:tag(d) for key,d in results.items()}:
            raise ValueError("stale database report")
        calls=read(out/"postgres/coverage.json")
        parts+=["## PostgreSQL 17.12","",
                f"Seven groups each booted five kernels. Each comparison below uses the same original kernel run within that group. The four estimates therefore share a control. Jobs used a local socket, ext4, synchronous commits, full page writes and fsync. The server ran as an unprivileged guest account. The setup and shutdown checks ran outside the job intervals.","",
                f"The original image’s separate trace mapped {calls['mapped_names']:,} function names to {calls['mapped_files']:,} files. The model used this trace and three new baseline measurements to forecast all four jobs before running the modified kernels. The 35-label and 45-label fits use exactly the same prior for each build. Errors are mean absolute differences in percentage points. Each model learned the four new outcomes after scoring, bringing its total to 49.",""]
        table(["Build","Kernel","All events","Fewer","35 labels","45 labels","Zero forecast"],
              [[k,fmt(d["all"]["change_pp"]),fmt(d["combined"]["change_pp"],3),
                f"{d['all']['lower_count']}/{d['pairs']}",*[f"{d[f]:.3f}" for f in
                 ["main_only_mae_pp","mae_pp","zero_mae_pp"]]] for k,d in results.items()])
        table(["Direct comparison","Kernel","All events","Kernel range","Fewer"],
              [[d["build"]+" vs "+d["reference"],fmt(d["all"]["change_pp"],3),
                fmt(d["combined"]["change_pp"],3),fmt(d["all"]["max_pp"],3)+" to "+fmt(d["all"]["min_pp"],3),
                f"{d['all']['lower_count']}/{pg['groups']}"] for d in pg["comparisons"]])
        pgrows=[]
        for key,d in results.items():
            for n in SQL:
                v=d["cases"][n]
                pgrows.append(dict(build=key,id=n,job=v["title"],output=v["check"],pairs=d["pairs"],
                                initial_pct=-v["main_only_pp"],forecast_pct=-v["predicted_pp"],
                                kernel_pct=-v["change_pp"],combined_pct=-v["combined_pp"],
                                low_pct=-v["max_pp"],high_pct=-v["min_pp"],lower_count=v["lower_count"],
                                absolute_error_pp=v["mae_pp"],nearest=v["nearest"],trace_overlap=v["overlap"],
                                flags=" / ".join(v["flags"])))
        csvfile(out/"postgres.csv",pgrows)
        csvfile(out/"postgres-groups.csv",[
            dict(group=i+1,build=k,id=n,base_kernel=v["before"][i],kernel=v["after"][i],
                 kernel_pct=-v["runs"][i],base_record=d["base"][i],record=d["changes"][i])
            for k,d in results.items() for n,v in d["cases"].items() for i in range(pg["groups"])])
        table(["Build","Job","Forecast","Kernel","All events","Fewer"],
              [[r["build"],r["job"],fmt(-r["forecast_pct"]),fmt(-r["kernel_pct"]),
                fmt(-r["combined_pct"],3),f"{r['lower_count']}/{r['pairs']}"] for r in pgrows])
        flagged=[k+" / "+n for k,d in results.items() for n in d["review"]]
        parts+=["Checks covered 512 prepared lookups, 64 committed updates, six passes over 101 aggregate rows and an ordered comparison of 16,384 rows after pg_dump and pg_restore. Counts include clients and validation. These small, cached runs do not estimate throughput, crash recovery or physical storage latency. See [per-job results](results/postgres.csv) and [raw matched counts](results/postgres-groups.csv).",""]
        if flagged:
            parts+=["Median kernel costs rose by more than 2% on "+", ".join(flagged)+".",""]
    if supplement.get("filesystems"):
        volumes=supplement["filesystems"]
        first=volumes[0]
        parts+=["## Git archives and database readback","",
                f"Each filesystem used a fresh guest and a private disk snapshot. All {len(volumes)} checks verified the same {first['files']} kernel source files, a tar round trip and Git tree `{first['git_tree']}`. Writable volumes hosted Git and SQLite. After a read-only remount, the guest verified the packed Git objects, checksums, hard link data and both databases, including all 1,861 retained rows from the WAL run.",""]
        if any(r["mode"]=="read-only" for r in volumes):
            parts+=["For the compressed read-only volumes the guest read the original files from the image, ran Git on the copied tree in temporary storage and compared the remounted filesystem with the unpacked archive. These jobs made no database writes.",""]
        table(["Build","Filesystem","Mode","Traced functions","Source files","Calls"],
              [[v["build"],v["filesystem"],v["mode"],f"{v['functions']:,}",f"{v['paths']:,}",f"{v['calls']:,}"] for v in volumes])
        parts+=["The table includes calls assigned to the tested filesystem only. It excludes ambiguous names and dependencies. Counts come from a function profile and include setup and verification. The [volume log](results/filesystems.csv) and [source locations](results/filesystem-calls.csv) are separate from the timed comparisons.",""]
        if (root/"rejected/f2fs-mount-01/README.md").exists():
            parts+=["Two earlier fixture runs stopped before a complete result. The [F2FS mount](rejected/f2fs-mount-01/README.md) needed a CRC32 checksum provider requested at run time. The [EROFS import](rejected/erofs-copy-01/README.md) needed a new working copy owned by its creator. Git retained its standard ownership check. Neither excluded run contributed a performance observation.",""]
    if "broadstack" in stats:
        s=stats["broadstack"]
        parts+=["## Wider x86-64 driver configuration","",
                f"The same three source edits changed kernel cost by {fmt(s['all']['change_pp'])} and combined cost by {fmt(s['kernel_plus_user']['change_pp'])} over {s['repeats']} pairs in the wider configuration. Both sides used the same module selection. The earlier guest model missed the held-out changes by {s['forecast']['mae_pp']:.3f} percentage points on average. The error after four local calibration jobs was {s['early']['mae_pp']:.3f}.",""]
    if "broadbase" in roll["registered"]:
        contract=read(root/"analysis/contracts/comparison.json")
        parts+=["### Why did the field names change?","",
            f"An early cross-configuration comparison stopped when the ordered `/proc` fingerprint changed. Independent boots reproduced both original digests. The wider reference kept all {contract['original_rows']} entries in order and added {contract['wide_rows']-contract['original_rows']} entries. One new header groups 75 Multipath TCP counters. No entry was deleted or renamed.",""]
        table(["Virtual file","Added heading or counter","Kconfig selection","Linux source"],
              [["/proc/"+v["path"],"MPTcpExt" if v["columns"]==75 else ", ".join(v["keys"]),
                v["config"],f"[{v['file']} · {v['line']}](notes/contracts/{v['file']})"]
               for v in contract["additions"]])
        parts+=["The [source-backed comparison](analysis/contracts/comparison.json) applies only to these two original configurations. The edited and optimized builds must reproduce the wide layout exactly. Every other workload check is still compared byte for byte. This contract was written after inspecting the configuration mismatch.",""]
    if "broadcov" in roll["registered"]:
        cov=read(root/"results/broadcov/coverage-summary.json")
        training=read(root/"config/broad-feedback.json")
        parts+=["### Fresh training on this configuration","",
                f"The instrumented guest linked built-in code only. The 25 training jobs recorded nonzero counters in {training['active']:,} compilation units. A separate 35-job run reached {cov['hit_lines']:,} of {cov['lines']:,} measurable lines ({100*cov['hit_lines']/cov['lines']:.2f}%) in {cov['files_hit']:,} files and {cov['hit_edges']:,} of {cov['edges']:,} branch edges.","",
                "The wider coverage build compiled net/core/skbuff.o without counters because adding them prevented GCC from resolving a compile-time assertion. The network buffer code and assertion stayed in all kernels. The compiler used only the training recording. The larger panel includes setup and collection activity. Its line counts are separate from the six-panel union on the original configuration. [Wider build by file](results/broadcov/line-coverage.csv).",""]
    if {"broadpilot","broadcov"}<=set(roll["registered"]):
        compare=read(root/"results/broadcov/diagnostics.json")
        parts+=["### How did the measurement configuration change?",""]
        if compare.get("attempt"):
            parts+=["The first diagnostic boot ran an optional device-tree startup test. One check required a PCI test device absent from the standard virtual machine. The guest emitted warnings and the run was rejected. The [boot records](rejected/broad-startup-01/README.md) describe the separate fixture checks. We excluded this startup test from all measured builds.",""]
            if compare["attempt"].get("arm64"):
                parts+=["A separate Arm64 fixture ran the same kernel and PCI device with two board descriptions. The [generic run](rejected/broad-startup-01/arm64/generic.txt) had three failures. [Describing the device](rejected/broad-startup-01/arm64/described.txt) yielded 388 device-tree passes and zero failures. The [auxiliary checker](rejected/broad-startup-01/arm64/described-summary.txt) still flagged five missing messages and four unmatched start markers. These validation boots are outside the performance data.",""]
        parts+=["A subsequent guest completed both coverage recordings. Its boot log also showed that IOMMU diagnostics were active. We kept this build as a control, then disabled the three optional diagnostic interfaces. Kconfig removed two dependent flags. Four compiled C objects disappeared. Both instrumented guests passed the same checks with the same userspace, firmware and QEMU. Only the final training recording supplied compiler feedback.",""]
        table(["Instrumented kernel","Files with hits","Lines reached","Measurable lines","Reached only here"],
              [[label,*[f'{compare[part][c]:,}' for c in ("files_hit","hit_lines","lines")],f'{compare[unique]:,}']
               for label,part,unique in (("broadpilot","pilot","only_pilot"),("broadcov","final","only_final"))])
        parts+=[f"The recordings shared {compare['common']:,} hit source lines. They are single observations under different configurations. Scheduling, boot activity and measurement overhead can shift line counts. They cannot establish a performance change. [Review the configuration and input changes](results/broadcov/diagnostics.json).",""]
    if "broadopt" in stats:
        s=stats["broadopt"]
        proof=read(root/"results/broadopt/wide-proof.json")
        gcc=read(root/"results/broadopt/compiler.json")
        policy=read(root/"results/broadopt/inline.json")
        controls=read(root/"results/broadopt/source-comparison.json")
        parts+=["### Isolating the compiler contribution","",
                f"Each of {s['repeats']} groups ran the original, the three source edits alone, and those edits with compiler feedback. All {proof['modules']:,} modules matched byte for byte between the two edited builds. The linked kernels shared a dependency graph. The build verified {proof['untouched']:,} unchanged objects outside the target list and recorded {len(proof['regenerated'])} regenerated boot objects.","",
                f"GCC confirmed profile use in {gcc['applied']:,} objects covering {gcc['confirmed_functions']:,} functions. It used ordinary settings for {gcc['fallback']} fallback objects. We withheld {len(gcc['unused'])} profiles. The earlier inlining policy applied to {policy['accepted']} active files.",""]
        if proof.get("map_additions"):
            parts+=["The optimized debug index names one more generated header. We regenerated it from the original Linux sources and verified its bytes. The same header already existed in the ordinary build directory. [Why the check initially stopped](METHODS.md#when-a-generated-header-appears-in-only-one-debug-index)",""]
        matched=[("Edits vs original",controls["edits_alone"]),
                 ("Compiler on top of edits",controls["compiler_on_edits"]),("Both vs original",s)]
        table(["Comparison","Kernel","Pairs lower","With userspace","Ten held-out jobs","Jobs over +2%"],
              [[title,fmt(v["all"]["change_pp"],3),f"{sum(n>0 for n in v['all']['runs'])}/{s['repeats']}",
                fmt(v["kernel_plus_user"]["change_pp"],3),fmt(v["holdout"]["change_pp"],3),
                ", ".join(v["review"]) or "None"] for title,v in matched])
        parts+=[f"The original combined model missed the ten held-out changes by {s['forecast']['mae_pp']:.3f} percentage points on average, compared with {s['early']['mae_pp']:.3f} after four local probes and {s['forecast']['zero_mae_pp']:.3f} for no change. These are familiar jobs on a different configuration. The individual medians need not add to the combined effect.","",
                "Review the [target list](models/broadopt/wide-plan.json), [compiler evidence](results/broadopt/compiler.json) and [same-group measurements](results/broadopt/source-comparison.json).",""]
        for suite,headline in (("applications","Development, storage and service jobs"),("exporter","Node Exporter"),("postgres","PostgreSQL")):
            path=root/"results/wide-apps"/(suite+".json")
            if not path.is_file():
                continue
            doc=read(path)
            if doc["image"]!=read(root/"builds/broadopt/build.json")["image"]:
                raise ValueError("different wide workload image")
            a=doc["all"]
            parts+=["### "+headline+" on the wider configuration","",
                    f"Across {doc['pairs']} additional matched pairs the kernel cost changed by **{fmt(a['change_pp'])}** and the total including userspace by **{fmt(a['combined_pp'])}**. The model used {doc['trained']} previous local observations. These jobs supplied no compiler feedback.",""]
            table(["Workload","Original effect","Forecast","Kernel","Including userspace","Pairs lower"],
                  [[r["title"],fmt(r["teacher_pp"]),fmt(r["predicted_pp"]),fmt(r["change_pp"]),
                    fmt(r["combined_pp"]),f"{r['lower_count']}/{doc['pairs']}"] for r in doc["cases"].values()])
            parts+=[f"Forecast error averaged {doc['mae_pp']:.3f} percentage points, compared with {doc['teacher_mae_pp']:.3f} for copying the earlier effect and {doc['zero_mae_pp']:.3f} for zero. [Results and trial identities](results/wide-apps/{suite}.json).",""]
    if (root/"results/counter-native.json").is_file():
        from counter_panel import report as decimal_section
        decimal_section(root,parts,table)
    if (root/"results/host-mix.json").is_file():
        from host_panel import report as host_section
        host_section(root,parts,table)
    if (root/"results/formatter-kernel.json").is_file():
        from formatter_panel import report as kernel_section
        kernel_section(root,parts,table)
    if (root/"results/entry-scope.json").is_file():
        from scope_panel import report as scope_section
        scope_section(root,parts,table)
    if (root/"results/collector-transfer.json").is_file():
        from collector_panel import report as scrapes
        scrapes(root,parts,table)
    if "fieldmix" in roll["registered"] and (root/"results/fieldmix-matched.json").is_file():
        from mix_panel import report as mix_section
        mix_section(root,parts,table)
    if "zpages" in roll["registered"]:
        from zpanel import report as module_section
        module_section(root,parts,table,fmt)
    if "joint" in roll["registered"]:
        from joint_panel import report as combined_section
        combined_section(root,parts,table,fmt)
    if supplement.get("module-traces"):
        evidence={key:read(root/"results/loadable"/(key+".json"))
                  for key in roll["registered"] if key in ("broadbase","broadstack","broadopt")}
        info=next(iter(evidence.values()))
        parts+=["## Running loadable modules","",
                f"In a separate guest for each wide build, we loaded {len(info['loaded'])} modules. Each guest verified {info['files']} source files ({info['source_bytes']:,} bytes) on CramFS, copied them to Minix, archived them on BFS and checked the restored files. All block devices lived in RAM. Each guest also configured {info['devices']} dummy interfaces, checked {info['snapshots']} network snapshots and unloaded every module.","",
                "The counts below come from a separate function profile between load and unload. They include only names with one source location among the running kernel and these modules. A zero means no unambiguous hits. The MTD module supplies a CramFS dependency. The fixture uses block devices.",""]
        table(["Build","Module","Traced functions","Calls"],[[key,path,
               sum(v["driver"]==k for v in x["functions"].values()),f"{x['calls'][k]:,}"]
               for key,x in evidence.items() for k,path in sorted(x["loaded"].items())])
        parts+=["[Per-function calls and source lines](results/module-traces.csv). These boots supplied no instruction counts.",""]
    transfers=[k for k in ("broadopt","armplusstack","rvstack") if k in stats]
    if transfers:
        parts+=["## What did a single new test contribute?","",
                "The selector uses earlier responses for the same source edits. For each job, it gives more weight to builds with matching function sizes before and after the edits. A single new measurement can then adjust that estimate. The comparison uses the same ten reserved jobs and previously unseen target measurements. All errors below are mean absolute errors in percentage points.",""]
        evidence=[read(root/"results"/k/"one-test.json") for k in transfers]
        tables=[]
        for doc in evidence:
            values=doc["holdout"]["scores"]
            tables.append([doc["build"],doc["selected"],*[f"{values[m]['mae_pp']:.3f}" for m in
                           ("zero","teacher","equal","before","one","standard")]])
        table(["Build","Selected job","Zero","Original x86","Equal weights","Binary weights","One job","Usual probes"],tables)
        for doc in evidence:
            k=doc["build"]
            a=doc["events"]
            b=doc["conventional_events"]
            ratio=100*a/b
            error=doc["holdout"]["scores"]
            change=error["one"]["mae_pp"]-error["before"]["mae_pp"]
            parts+=[f"**{k}** used {a:,} kernel and user events in its single probe pair, {ratio:.1f}% of the {b:,} events in the {len(doc['conventional'])} usual jobs. Applying the one-job correction changed error by {change:+.3f} points relative to binary weights alone. [Selection and weights](models/{k}/one-test/design.json) · [Predictions before the full test](models/{k}/one-test/forecast.json) · [Actuals](results/{k}/one-test.json)",""]
        parts+=["Each strategy uses two new boots. Counts exclude boot, preparation and the no-op controls. Earlier builds had already run these jobs. A small prediction error cannot establish that an unexecuted job returns the correct output.",""]
        tests=[doc for doc in evidence if doc["build"] in ("armplusstack","rvstack")]
        if tests:
            parts+=["### What happens when an earlier build changes the direction?","",
                    "After observing the wider x86 result we fixed a [second rule](models/probe-guard/policy.json) for the next two configurations. It recomputes the correction with each donor omitted in turn. A change of sign suppresses the update. When the directions agree, the smallest supported adjustment wins. Both one-job forecasts use the same new measurement and were saved before the usual calibration. Differences in mean absolute error below use the same ten reserved jobs.",""]
            comparisons=[]
            for original in tests:
                k=original["build"]
                guarded=read(root/"results"/k/"probe-guard.json")
                if tag(original)!=guarded["original"]:
                    raise ValueError("inconsistent guard attribution")
                kept=guarded["reserved"]
                losses=guarded["holdout"]["scores"]
                comparisons.append([k,kept["suppressed"],kept["reduced"],kept["unchanged"],
                                    *[f"{losses[m]['mae_pp']:.3f}" for m in ("before","one","guarded","standard")]])
            table(["Build","Suppressed","Reduced","Unchanged","No update","One job","With check","Usual probes"],comparisons)
            for original in tests:
                k=original["build"]
                parts+=[f"**{k}** · [Before ordinary calibration](models/{k}/one-test/guard.json) · [Per-job errors and retained adjustments](results/{k}/probe-guard.json)",""]
            parts+=["The donor set is small and related. This sensitivity check cannot detect a mistake shared by all donors. [Method](METHODS.md#when-should-one-result-change-other-forecasts)",""]
    if "rvstack" in stats:
        s=stats["rvstack"]
        rv=read(root/"builds/rvbase/build.json")
        parts+=["## RISC-V transfer","",
                f"The same reporting patch changed kernel instruction cost by {fmt(s['all']['change_pp'])} and total instruction cost by {fmt(s['kernel_plus_user']['change_pp'])} on the 64-bit RISC-V guest. The reference contained {rv['objects']:,} primary compilation units and {len(rv['modules']):,} modules. The original forecast missed by {s['forecast']['mae_pp']:.3f} percentage points and the regular calibration by {s['early']['mae_pp']:.3f}.","",
                "This test uses QEMU virt and OpenSBI. The low address count can include firmware instructions. The comparison uses fresh guests with the same board and firmware. The ten scored jobs were known on other architectures. [Application checks against the original x86-64 guest](results/rvbase/cross-checks.json)",""]
    if "armplusstack" in stats:
        s=stats["armplusstack"]
        info=read(root/"config/armplus.json")
        ab=read(root/"builds/armplus/build.json")
        parts+=["## Wider Arm64 transfer","",
                f"With the same three reporting edits, kernel instruction cost changed by {fmt(s['all']['change_pp'])} and total cost by {fmt(s['kernel_plus_user']['change_pp'])} across {s['repeats']} pairs of 35 jobs. We compared Arm64 guests with the same drivers. Across the ten held-out jobs the x86-64 forecast missed by {s['forecast']['mae_pp']:.3f} percentage points on average. After calibration the error was {s['early']['mae_pp']:.3f}.",
                "",f"Kconfig enabled {len(info['extras']):,} additional module options. Of these, {len(info['outside_wide']):,} were previously absent from both reference configurations. The Arm64 build produced {len(ab['modules']):,} loadable files. The guest boots used built-in devices. Compiling a module does not establish runtime coverage.",""]
    if "armstack" in stats:
        s=stats["armstack"]
        parts+=["## Arm64 transfer","",
                f"The identical patch produced a median of {fmt(s['all']['change_pp'])} kernel events relative to the original Arm64 image. The all-events change was {fmt(s['kernel_plus_user']['change_pp'])}. The uncalibrated x86-64 prior missed by {s['forecast']['mae_pp']:.3f} percentage points, compared with {s['early']['mae_pp']:.3f} after Arm64 calibration.",
                "","This tests a second instruction set, CPU model and kernel configuration on familiar workloads. Of the 37 cross-platform checks, only the hashes of the compiled utilities and the configuration-dependent list of procfs fields differed. Every test uses its own architecture’s reference output. Raw counts are compared within an architecture.",""]
    if "coverage" in roll["registered"]:
        c=read(root/"results/coverage/coverage-summary.json")
        parts+=["## Measured reach","",
                f"On the instrumented x86-64 build, {c['hit_lines']:,} of {c['lines']:,} measurable source lines ({100*c['hit_lines']/c['lines']:.2f}%) and {c['hit_edges']:,} of {c['edges']:,} compiler branch edges recorded an event. At least one line was hit in {c['files_hit']:,} files. These denominators include only instrumented compilation units. The data include collection activity.",""]
    if (root/"results/hardware/union.json").is_file():
        h=read(root/"results/hardware/union.json")
        u=h["merged"]
        d=h["drivers"]
        parts+=["## Device workloads and startup","",
            "The virtual PC transferred an archive of 346 source files and a 2 MiB payload through SATA and Virtio SCSI on ext4, then through USB storage on FAT32. Each volume was unmounted and remounted read-only for comparison. Two Ethernet adapters on a private emulated hub transferred 4 MiB over HTTP between guest network namespaces.","",
            f"The application panel, device jobs and a separate startup and setup recording reached **{u['union']:,} distinct lines** in {u['files_hit']:,} files. That is {100*u['union']/u['measurable']:.2f}% of measurable lines in this instrumented configuration. The device tests passed on {len(supplement.get('device-checks',[]))} x86-64 performance images. The device and startup counts were collected separately from compiler training.",""]
        table(["Scope","Main","New on devices","Further startup","Union","Measurable"],
              [[label,*[f"{r[a]:,}" for a in ["panel","additional_device_lines","further_boot_lines","union","measurable"]]]
              for label,r in [("All",u),("Drivers",d)]])
        parts+=["The startup recording includes guest preparation, a no-op control and coverage collection. New lines are counted in table order using the source path and line number on the exact same image. [Compare source areas](results/source-reach.csv) or [inspect checks](results/device-checks.csv).",""]
    if (root/"results/exposure/summary.json").exists():
        x=read(root/"results/exposure/summary.json")
        rows=x["total"]
        parts+=[f"## Coverage across {len(x['labels'])} recordings","",
                f"All recordings used one x86-64 coverage image. Together they reached {x['files_hit']:,} of {x['files']:,} instrumented release paths. The first three columns of new hits use the same order as the device table. Each later column counts newly visited entries only.",""]
        table(["Metric","Main","Devices","Startup","Exporter","Other apps",*(["PostgreSQL"] if "postgres" in x["labels"] else []),"Total","Eligible","Share"],
              [[label,*[f"{r['new_'+p]:,}" for p in x["labels"]],f"{r['union']:,}",f"{r['measurable']:,}",
                f"{100*r['union']/r['measurable']:.2f}%"] for label,r in
               [("Source lines",rows["lines"]),("Branch edges",rows["branches"]),
                ("Function instances",rows["functions"])]])
        parts+=["A source line counts once by path and line number. Function instances and branches count separately in each compiler unit, including multiple instantiations of one inline function. The analysis checks ordered branch and block identifiers before combining hits. Coverage includes some collection activity and excludes files and paths that GCC did not instrument. [Subsystem totals](results/exposure/subsystems.csv) and [per-file counts](results/exposure/files.csv) show independent as well as incremental reach.",""]
    if supplement.get("four-job-replay"):
        parts+=["## Retrospective workload selection","",
                "This replay uses the saved full-run medians to reveal only four training labels. The other ten jobs remain reserved for scoring. The number of jobs is fixed across the three strategies. The instruction cost of those jobs can differ substantially. Physical probes have separate measurements and stopping decisions.",""]
        table(["Build","Active error","Cheapest error","Random median error","Active cost","Cheapest cost"],
              [[x["build"],*[f"{x[k+'_mae_pp']:.3f} pp" for k in ("active","cheap","random")],
                f"{x['active_cost_pct']:.2f}%",f"{x['cheap_cost_pct']:.2f}%"]
               for x in supplement["four-job-replay"]])
        parts+=["Errors are mean absolute differences on ten reserved cases. The random column is the median over 64 fixed permutations. Cost is a share of baseline events for the full 35-job panel, including guest userspace and excluding startup and profiling. [All budgets](results/replay-budget.csv) range from zero through 25 jobs. Combined builds begin with predictions from prior changes.",""]
    if supplement.get("tree"):
        world=supplement["tree"][0]
        shared=world["both"]+world["all_three"]
        x86=world["x86_only"]+shared+world["x86_rv"]
        arm=world["arm_only"]+shared+world["arm_rv"]
        rv=world["rv_only"]+world["x86_rv"]+world["arm_rv"]+world["all_three"]
        inputs=load_gz(root/"results/tree.json.gz")
        parts+=["## What the builds covered","",
                f"Linux 6.12.123 has **{world['paths']:,} regular files** in this archive, including documentation and tools. Of these, {world['code_suffix']:,} have C, header, assembly or Rust suffixes. Each path counts once across revisions, including revisions where its contents differ. Generated outputs and symbolic links are outside these totals.","",
                f"Across {len(inputs['keys'])} builds, {world['compiled']:,} distinct files were primary compiler inputs. x86-64 accounted for {x86:,}."+
                (f" Arm64 accounted for {arm:,}, including {shared:,} paths shared with x86-64." if inputs["arm"] else "")+
                (f" RISC-V accounted for {rv:,}, including {world['rv_only']:,} outside both earlier architectures. All three compiled {world['all_three']:,} common paths." if inputs["rv"] else ""),"",
                f"Kbuild command records for {inputs['graphs'].bit_count()} builds name {world['input']:,} source and include paths. Debug information maps linked function entries to {world['mapped']:,} files. In {inputs['profiles'].bit_count()} profiled revisions, {world['profiled']:,} paths had a uniquely located function called more often in a job than in its control. The x86-64 coverage recordings together reached {world['line_hit']:,} paths." if world["measurable"] else f"The builds mapped functions to {world['mapped']:,} regular files.","",
                "The sets overlap. A header can have line hits with no standalone object, and inlined code may have no visible function calls. [Directory totals](results/tree.csv) and the [full file-by-build table](results/release-files.csv.gz) distinguish these layers. Blank cells indicate no positive evidence in these recordings.",""]
        totals=inputs.get("agreement",{})
        if totals.get("repeated"):
            parts+=["## Shared binaries with verifiable source","",
                    f"Out of {totals['unique_binary_hashes']:,} distinct binary hashes, {totals['repeated']:,} occur in more than one build. **{totals['usable']:,} of these** have at least one mapped source file whose path and bytes agree in every matching context. This includes {totals['usable_modules']:,} of {totals['repeated_modules']:,} shared module hashes.","",
                    f"The [per-binary table](results/shared-source.csv.gz) covers {totals['union']:,} distinct pairs of a repeated binary hash and a mapped path. Across these pairs, {totals['accepted']:,} passed the agreement check, {totals['absent']:,} had incomplete mappings and {totals['different']:,} lacked a single verified source version. The accepted pairs represent {totals['distinct_files']:,} distinct path and content combinations. The test uses function-entry locations and recorded source bytes. It says nothing about the rest of the software configuration or the workloads it ran.","",
                    "Use [shared source extraction](README.md#extract-a-source-file-without-guessing-the-build) to list the exact paths and see which input hashes support them.",""]
    if supplement.get("file-jobs"):
        examples=[x for x in supplement["file-jobs"] if x["source"]=="mm/memory.c" and x["build"] in ("base","locality","tuned","adapted","armbase")]
        parts+=["## Which workloads exercise a source file?","",
                "For each profiled source file, select up to four jobs using only the 25 training traces and baseline costs. Each step maximizes the additional log-weighted call activity per event. The costs below are a share of the corresponding architecture’s 25-job baseline, excluding setup. Overlap counts names observed in the selected jobs and in the reserved jobs. Look up [all profiled files](results/file-jobs.csv) or ask the viewer which jobs cover a path.",""]
        if examples:
            parts+=["For `mm/memory.c` the model selected the following workloads. A shared function name does not establish shared code paths or validate a change.",""]
            table(["Build","Jobs in order","Est. cost","Training names","Reserved names reached","Cheapest set, overlap and cost"],
                  [[x["build"],x["jobs"],f"{x['estimated_train_pct']:.2f}%",f"{x['observed_names']}/{x['eligible_names']}",f"{x['held_overlap']}/{x['held_names']}",f"{x['cheapest_held_overlap']}/{x['held_names']} at {x['cheapest_train_pct']:.2f}%"] for x in examples])
            parts+=["The comparison chooses the same number of cheapest jobs with activity in that file. It can cost less. Both strategies see the same training traces. Only after selecting the jobs does the replay count names in the reserved panel.",""]
    b=roll["boundaries"]
    if b["accepted"]:
        parts+=["## Measurement integrity","",
                f"Replaying the saved serial logs and counter files checked {b['intervals']:,} intervals across {b['accepted']} counted boots, including the small control in each boot. Userspace instruction counts ranged from {b['minimum']:.3f} to {b['maximum']:.3f} times their within-architecture, same-job median. This ratio is diagnostic. See [per-boot checks](results/interval-checks.csv).",""]
        if b["excluded"]:
            for ex in b["excluded"]:
                if ex.get("experiment")=="formatter":
                    parts+=[f"In the five-kernel formatter study, the control failed the interval check in group {ex['group']}. "
                            f"We excluded all {ex['excluded']} submitted guests from that attempt. We restarted all {ex['scheduled']} guests with the same order and frozen predictions. "
                            f"The [failed control and the original logs](rejected/{ex['folder']}/README.md) remain available for verification.",""]
                    continue
                parts+=[f"An initial additional application pair had an invalid measurement boundary on one side. The analysis excluded both original observations and repeated the pair with unchanged inputs. The original forecast stayed fixed. The [original logs and explanation](rejected/{ex['folder']}/README.md) are preserved. The new checks were introduced after this observation and were applied to the earlier measurements too.",""]
    if supplement.get("error-bands"):
        parts+=["## How far could a forecast be off?","",
            "This retrospective check keeps the initial prediction fixed for each job. It estimates a typical upper error from the training outcomes after removing all active probes. For n available residuals, use absolute error at ascending rank ceil(0.90 × (n + 1)). The interval extends by that many percentage points on both sides of a prediction.","",
            "It takes the remaining training observations to set the width. These intervals were unavailable at the instant of the early forecast. Selection and related workloads can shift the error distribution. A wide band can cover every test and still be uninformative. The nominal quantile does not confer a 90% probability of coverage on another program.",""]
        table(["Build","Calibration jobs","Half-width","Inside","Outside","Excluded zero"],
              [[r["build"],r["calibration_jobs"],f"{r['radius_pp']:.3f} pp",
                f"{r['inside']}/{r['holdout']}",r["missed"] or "—",r["directional"]] for r in supplement["error-bands"]])
        parts+=["The [case table](results/band-cases.csv) lists every held-out error and the [summary](results/error-bands.csv) flags changes that went in the opposite direction even when the interval excluded zero.",""]
    if supplement.get("location-prediction"):
        parts+=["## Learning binary-to-source associations","",
                "Each revision is evaluated with its path labels hidden. Earlier uniquely named functions in the same module vote in the closest group by architecture, configuration, size and binding. A new name or conflicting vote leads to abstention. Verified debug locations remain authoritative. The model then learns the current labels, including corrections.","",
                "The denominator below includes uniquely named functions with a known path. The edited column counts only functions mapped to patched source files. Large numbers of repeated functions make within-configuration accuracy an optimistic guide to a new platform.",""]
        subset={(r["build"],r["subset"]):r for r in supplement["location-prediction"]}
        table(["Build","Eligible","Predicted","Wrong","Abstained","Edited correct / eligible"],
              [[k,f"{x['resolved']:,}",f"{x['guessed']:,}",f"{x['errors']:,}",f"{x['abstained']:,}",
                f"{e['correct']:,} / {e['resolved']:,}" if e["resolved"] else "—"]
               for k in roll["registered"] if (k,"all") in subset
               for x,e in [(subset[k,"all"],subset[k,"edited"])]])
        parts+=["The first build supplies the initial examples. [All cohorts and previous-build baseline](results/location-prediction.csv) include ambiguous and unlabelled totals. The prediction and training records can be replayed from the build indexes.",""]
    from registration_cost import review as registration_times
    for timing in registration_times(root,ledger(root)):
        parts+=["### Updating the file predictor","",
                f"The last update in a prefix of {timing['n']} revisions, ending at `{timing['build']}`, took a median {timing['restore']:.2f} CPU seconds when we restored prior labels from checked indexes. Recomputing all historical scores took {timing['full']:.2f} CPU seconds. Every prediction record agreed.","",
                f"Median CPU time saved across {timing['groups']} [paired comparisons]({timing['path']}) was {timing['median']:.2f}% (range {min(timing['gains']):.2f}% to {max(timing['gains']):.2f}%). We alternated method order. This small sample times just the file predictor. It excludes kernel builds, workload runs, journal checks, other models and publication. A full audit still replays every score.",""]
    if supplement.get("kbuild"):
        graphs=supplement["kbuild"]
        checked=sum(r["identical_relink"] for r in graphs)
        parts+=["## Compiler inputs","",
                "Kbuild records direct and transitive input dependencies. These include headers that have no separate compiled function. Counts omit generated or external paths. The same dependency can be shared by many objects. Execution evidence is reported separately.",""]
        table(["Build","Objects","Release files","File edges","Config references"],
               [[x["build"],f"{x['units']:,}",f"{x['paths']:,}",f"{x['edges']:,}",f"{x['config_edges']:,}"] for x in graphs])
        if checked:
            parts+=[f"A second incremental build and link in the same workspace reproduced the image, debug ELF, source index and modules byte for byte on {checked} revisions. The [Kbuild table](results/kbuild.csv) lists these revisions. This check used the original toolchain and build paths.",""]
    from check_replay_mismatch import review as diagnostics
    attempts=diagnostics(root,ledger(root))
    if attempts:
        parts+=["## Rebuilds that did not match","",
                "These relocated builds finished but failed the exact comparison. Only the original images are associated with the measurements. The differing section lists compare file-backed ELF contents. Matching code in one section is insufficient to establish an identical binary.",""]
        table(["Build","Different outputs","Different ELF sections","Different modules","GCC profiles accepted"],
              [[f"[{r['build']}](analysis/diagnostics/{r['build']}/diagnostic.json)",
                ", ".join(r["different"]) or "None",(", ".join(r["changed"]) or "None") if len(r["changed"])<=6 else f"{len(r['changed'])} including .text" if ".text" in r["changed"] else f"{len(r['changed'])} sections",len(r["modules"]),
                r["profiles"] if r["profiles"] is not None else "—"] for r in attempts])
        for attempt in attempts:
            name=attempt["build"]
            details=read(root/"analysis"/"diagnostics"/name/"diagnostic.json")
            differences=details.get("flag_differences",{})
            if differences.get("extra"):
                labels=", ".join("`"+p+"`" for p in differences["extra"])
                parts+=[f"The first `{name}` replay applied extra inlining to {labels}. These objects used ordinary inlining in the measured kernel. See the [inlining records](analysis/diagnostics/{name}/inline.json) and [recipe correction](METHODS.md#which-compiler-settings-belong-to-refreshed-files).",""]
    if supplement.get("clean-rebuilds"):
        parts+=["## Rebuilding in new directories","",
                "Each run below began with the upstream archive, an empty object directory and a compact build recipe. For profile-guided builds the compiler reused the training counters in the recipe. It rebuilt the kernel and every configured module. Checks covered the boot image, debug ELF, executable section, build ID, configuration and module bytes. The host and toolchain stayed the same.",""]
        table(["Build recipe","GCC profiles applied","Modules matched","Boot image SHA-256"],
              [[f"[{x['build']}](analysis/recipes/{x['build']}/recipe.zip)",str(x["profiles"]),
                str(x["modules"]),x["image"]] for x in supplement["clean-rebuilds"]])
        parts+=["[Checksums](results/clean-rebuilds.csv) and the build logs under `analysis/recipes` let you compare a replay. A binary match allows reuse of the original workload evidence. It says nothing about performance on other machines.",""]
    if supplement.get("incremental-rebuilds"):
        parts+=["### Incremental checks after the clean reference","",
                "Following a successful clean build in another directory, each step verified the previous boot and debug images and every module before reusing its object directory. Each result below matched the recorded image, ELF, executable section, build ID and every module. These are incremental checks using the [recorded build procedure](tools/wide_replay.py).",""]
        table(["Input","Rebuilt revision","Matching modules","Boot image SHA-256"],
              [[r["starting"],f"[{r['build']}](analysis/incremental/{r['build']}/proof.json)",
                f"{r['count']:,}",r["image"]] for r in supplement["incremental-rebuilds"]])
        parts+=["[All checksums](results/incremental-rebuilds.csv) · [Source and compiler replay](METHODS.md#checking-debug-paths-on-the-wider-kernel)",""]
    if supplement.get("line-transfer"):
        from line_panel import report as report_lines
        report_lines(root,supplement["line-transfer"],parts,table)
    if (root/"models/first-lines/protocol.json").exists():
        from first_panel import report as report_first
        history=ledger(root)
        report_first(root,history,parts,table)
        if (root/"models/entry-confidence/plan.json").exists():
            from confidence_panel import report as report_confidence
            report_confidence(root,history,parts,table)
    if supplement.get("new-locations"):
        rows=supplement["new-locations"]
        parts+=["## Where did previously unseen functions come from?","",
                "The first build initializes memory. The table below tests only identities without an earlier verified file. In a separate replay, a guess needs either a unique earlier compiler family or previously known neighbors pointing to the same path on both sides in link order. A conflict with the family vote prevents a guess. Paths from this build are hidden until scoring. Every navigation link still uses verified DWARF information.",""]
        table(["Build","Eligible new","Offered","Correct","Wrong","Withheld"],
              [[r["build"],f"{r['tested']:,}",f"{r['offered']:,}",f"{r['correct']:,}",
                f"{r['errors']:,}",f"{r['abstained']:,}"] for r in rows
               if r["subset"]=="combined" and r["tested"] and r["build"]!="base"])
        parts+=["A first appearance in this replay means a new module and name combination. It can be a compiler clone of a familiar function. The [separate family and neighbor results](results/new-locations.csv) show how often each rule was useful. A file with no earlier labels cannot be recovered from this dictionary.",""]
    if supplement.get("source-ranking"):
        selected=[r for r in supplement["source-ranking"] if r["subset"]=="new" and r["tested"]]
        if selected:
            total=lambda field:sum(r[field] for r in selected)
            model=total("offered")
            naive=total("single_body")
            parts+=["## Can it find the file for a new function?","",
                "This replay gives the learner the exact source and compiler input list. It hides today’s debug locations. A logistic model fitted on previous builds ranks source files that mention the function. Only an unambiguous high-scoring proposal counts. The simple rule takes the sole definition-shaped match when one exists.","",
                f"Of {total('tested'):,} new module and name combinations with known answers, the model offered {model:,} files. It got **{total('correct'):,} correct**, made **{total('errors'):,} errors** and withheld {total('abstained'):,}. The simple rule offered {naive:,}, with {total('single_correct'):,} correct and {naive-total('single_correct'):,} errors. The model gained {total('gained'):,} correct matches and lost {total('lost'):,} that the simple rule found.",""]
            table(["First build","New names","True file present","Correct","Wrong","Withheld","Within 3 lines","Simple rule correct"],
                  [[r["build"],*[f"{r[n]:,}" for n in ("tested","reachable","correct","errors","abstained","near","single_correct")]] for r in selected])
            parts+=["The line check counts correct files whose proposed name token is within three lines of the outermost debug entry. A token can be a call, a declaration or a definition. Neither this model nor the simple rule supplies navigation links. See [all cohorts](results/source-ranking.csv) and [coefficients after each build](results/ranking-fit.csv).",""]
    if supplement.get("source-review"):
        orders=supplement["source-review"]
        one={(r["build"],r["rule"]):r for r in orders if r["budget_pct"]==1 and r["checked"]}
        main=[r for (k,rule),r in one.items() if rule=="combined"]
        parts+=["## Which file assignments needed a second look?","",
            "This test allows checking the first 1% of accepted first-time proposals per revision, rounded down. It hides the answers until the review order is fixed. A flagged mistake counts only when the verified file differs. The tool opens the debug entry for every source link, including those it ranked incorrectly.","",
            "Each rule column gives the number of mistaken assignments found within that same budget. **Score** starts from the weakest source match. **Learned** uses earlier mistakes to adjust the order. **Inputs** starts with proposals inconsistent with a complete module input list, then uses the original score. **Both** applies the learned order inside those groups. **Uniform** is the expected count for a random sample of that size.",""]
        table(["Build","Phase","Proposed","Wrong","Checked","Uniform","Score","Learned","Inputs","Both","Missed"],
              [[r["build"],r["phase"],f'{r["offered"]:,}',r["errors"],f'{r["checked"]:,}',f'{r["uniform_mean"]:.2f}',
                *[one[r["build"],mode]["caught"] for mode in ("score","learned","inputs","combined")],r["missed"]]
               for r in main])
        parts+=["The design rows informed the choice of model. [Weights before the wider build](models/review/pre-wide.json) and [the full 1% and 5% comparison](results/source-review.csv) separate these cases from transfer. A low score for review does not certify an assignment. Even a highly accurate file predictor can make mistakes that are hard to rank.",""]
    if supplement.get("module-ranking"):
        by={(r["build"],r["subset"]):r for r in supplement["module-ranking"]}
        sequence=[by[p] for p in [("armstack","all"),("broadbase","unseen_modules"),("broadstack","all")] if p in by]
        parts+=["## Reading the module build records","",
            "This second model uses the object files that Kbuild linked into each module, the headers those objects included and nearby names in the same linked section. The Arm64 pilot held out whole modules by a fixed hash of their names. That configuration informed the design. The model then refit on the Arm64 labels for transfer to the wider x86-64 build.","",
            "Each file column gives correct / wrong. The first rule looks for a sole definition-shaped match across the build. The second restricts matches to the module’s inputs. The learned rule supplements those matches only when earlier examples support doing so. The line comparisons count exact matches on the second rule’s proposals. Supplemental guesses never supply a line.",""]
        table(["Cohort","Names","Build-wide","Module inputs","With learning","Withheld","Token line","Brace line","Learned line"],
              [[r["cohort"],f"{r['tested']:,}",f"{r['unrestricted']-r['unrestricted_errors']:,} / {r['unrestricted_errors']:,}",
                f"{r['scoped']-r['scoped_errors']:,} / {r['scoped_errors']:,}",f"{r['correct']:,} / {r['errors']:,}",
                f"{r['withheld']:,}",f"{r['token_exact']:,}",f"{r['brace_exact']:,}",f"{r['line_exact']:,}"] for r in sequence])
        parts+=["The [component results](results/module-ranking.csv) include incomplete compiler references, added matches and lost line predictions. The wider-build transfer counts only modules absent from earlier builds. The repeat after the edits checks consistency on familiar modules. Only verified entries are used for source navigation." if len(sequence)>1 else "The [component results](results/module-ranking.csv) include incomplete compiler references, added matches and lost line predictions. Only verified entries are used for source navigation.",""]
    if "armplus" in roll["registered"]:
        table_probes(root,parts,table)
    links=[(key,s) for e in ledger(root) for key,s in e["update"].get("linked_inputs",{}).items()]
    if links:
        docs=[read(root/"analysis/linked"/(key+".json")) for key,_ in links]
        if any(d["key"]!=key or tag(d)!=s for d,(key,s) in zip(docs,links)):
            raise ValueError("changed module inputs")
        parts+=["### Tracing generated inputs to linked modules","",
                "The original compiler graph follows release files. Some components are generated during the build. We followed their Kbuild source declarations and retained the command file, object and generated source. All recorded component references in the builds below now have primary input paths. This extra evidence is available during source lookup. It did not change the forecasts or supply a missing function label during scoring.",""]
        table(["Build","Modules","Primary object references","Generated objects","Additional source paths"],
              [[f"[{k}](analysis/linked/{k}.json)",f"{d['count']:,}",f"{d['parts']:,}",str(len(d["generated"])),
                str(len(d["additional"]))] for (k,_),d in zip(links,docs)])
        parts+=["Try `Show inputs for lib/raid6/raid6_pq.ko` in the explorer and open `@build/lib/raid6/tables.c`. This generated data file can have no function entry at all. A link record cannot tell us whether the driver was loaded.",""]
    if supplement.get("location-filter"):
        parts+=["### Which proposed paths would the tool withhold?","",
                "A second pass uses earlier verified outcomes to decide which suggestions to keep. It asks for 50 scored answers in the same evidence class, at most 2% errors overall and at most 5% in the most recent revision with at least 25 answers. A new family match gets a separate history from neighbors alone. These thresholds were chosen after seeing the first ten revisions. Their performance on those ten is retrospective. A past error rate gives no guarantee for a different architecture or build.",""]
        table(["Build","Stage","Eligible","Offered","Wrong","Withheld correct","Withheld wrong"],
              [[r["build"],r["phase"],f"{r['tested']:,}",f"{r['offered']:,}",f"{r['errors']:,}",
                f"{r['correct_withheld']:,}",f"{r['wrong_withheld']:,}"] for r in supplement["location-filter"]
               if r["tested"] and r["build"]!="base"])
        parts+=["[Full filter results](results/location-filter.csv) include the earlier evidence phase, abstentions and a digest of each proposed set. Every correction comes from the matched binary's verified labels.",""]
    if "guided" in roll["registered"]:
        parts+=["## Workload-guided compilation",""]
        x=read(root/"results/guided/compiler.json")
        parts += [f"GCC confirmed profile feedback on {x['applied']:,} objects and {x['confirmed_functions']:,} functions, with {x['confirmed_arcs']:,} edge counts read. {x['fallback']:,} objects used the ordinary compiler settings. See the independent change table for measured effects.",""]
    if "locality" in roll["registered"]:
        x=read(root/"models/locality/plan-compiler.json")
        y=read(root/"results/locality/inline.json")
        parts+=[f"The next compiler build applied larger inlining budgets in {y['accepted']} of {len(x['units'])} selected C units. The selected units accounted for {x['selected_hits']:,} original training calls out of {x['eligible_hits']:,} in eligible files. See [source reach](results/source-reach.csv) for the per-subsystem denominators.",""]
    for k,v in roll["primary"].items():
        s=stats[k]
        parts+=["## "+v["title"]+" by workload","",f"{s['repeats']} fresh matched pairs on {v['arch']}. Rows are ordered by median reduction in kernel instruction events.",""]
        table(["Workload","Split","Median","Range","Fewer"],
              [[jobs[n]["title"],jobs[n]["split"],fmt(x["change_pp"]),fmt(x["max_pp"])+" to "+fmt(x["min_pp"]),
                f"{x['lower_count']}/{s['repeats']}"] for n,x in sorted(s["workloads"].items(),key=lambda a:-a[1]["change_pp"])])
    parts+=["## Reproduction","",f"The saved experiment contains {len(roll['registered'])} registered builds and {roll['completed_boots']} completed guest boots, including validation and profiling. The logs contain {roll['job_intervals']:,} job intervals including controls, repeated runs and profiling. See [methods](METHODS.md), [data by build](results/builds.csv), [raw pairs](results/raw-pairs.csv) and [forecasts](results/forecasts.csv).",
            "","Ledger head","",roll["ledger"],""]
    (root/"REPORT.md").write_text("\n".join(parts))


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,default=ROOT)
    report(p.parse_args().root)
