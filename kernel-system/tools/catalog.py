#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Pack an offline, exact-build question tool with deduplicated source snapshots."""
import argparse
import base64
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import re
from provenance import ROOT, load_gz, digest, canon, write_gz, config_name, reference_build
from surface import read, tag
from learn import ledger, identity
from run import cases


def packed(data):
    return base64.b64encode(gzip.compress(data, compresslevel=6, mtime=0)).decode()


def if_exists(p, default=None):
    return read(p) if p.exists() else default


def compact_sources(data,sources,release):
    """Omit only unmodified versions recoverable from the accompanying release."""
    embedded=set()
    observed=defaultdict(int)
    module_paths=set()
    keep={"init/main.c","mm/memory.c","mm/filemap.c","fs/seq_file.c","lib/sort.c",
          "kernel/rcu/tree.c","kernel/rcu/tree_exp.h","net/ipv4/netfilter/iptable_nat.c"}
    for item in (data.get("probes") or {}).get("examples",[]):
        keep.update([item["path"],item["primary"]])
    for key,build in data["builds"].items():
        keep.update(build["changed"])
        for n in data["hits"].get(key,{}):
            observed[n]|=build["bit"]
        for name in ("appTrace","exportTrace","postgresTrace","deviceTrace"):
            for n in build.get(name,{}).get("hits",{}):
                observed[n]|=build["bit"]
        module_paths.update(build.get("loadable",{}).get("loaded",{}).values())
        module_paths.update(build.get("ramTrace",{}).get("modules",{}).values())
        module_paths.update(build.get("jointTrace",{}).get("modules",{}).values())
        for group in build.get("ranker",{}).get("review",{}).get("samples",{}).values():
            for sample in group:
                keep.add(sample["verified"])
                keep.add(sample["proposed"])
        for row in build.get("storage",{}).values():
            module_paths.update(mod["path"] for mod in row["drivers"])
            for item in row["traces"].values():
                observed[item["name"]]|=build["bit"]
        for samples in build.get("ranker",{}).get("examples",{}).values():
            for sample in samples:
                keep.update(v for v in sample.values() if isinstance(v,str) and v in data["files"])
    for path,row in (data.get("reach") or {}).get("byPath",{}).items():
        if row["lines"][1]>0:
            keep.add(path)
    for n,path,line,size,binding,module,mask in data["symbols"]:
        if path and (mask&observed.get(n,0) or module and module in module_paths):
            keep.add(path)
    for path,hashes in data["files"].items():
        for digest in hashes:
            if (path in keep or path not in release["files"] or release["files"][path][1]!=digest):
                embedded.add(digest)
    cropped={h:blob for h,blob in sources.items() if h in embedded}
    omissions={sha for path,group in data["files"].items() for sha in group if sha not in cropped}
    if not data.get("library") or not cropped or set(cropped)!=embedded or set(cropped)|omissions!=set(sources):
        raise ValueError("missing portable source data or release adapter")
    return cropped


def web_masks(data):
    """Preserve all build bits during JSON transfer. The ordinary 31-bit case is unchanged."""
    if len(data["ids"])<=31:
        return data
    def unit(value):
        if type(value) is not int or value<0 or value.bit_length()>len(data["ids"]):
            raise ValueError("invalid revision membership")
        return value if value<2**31 else hex(value)
    data["membership"]="integer-or-hex"
    for key,b in data["builds"].items():
        b["bit"]=unit(b["bit"])
    for row in data["symbols"]:
        row[6]=unit(row[6])
    for mapping in [data["traceable"],*data["files"].values()]:
        for key in mapping:
            mapping[key]=unit(mapping[key])
    tree=data.get("tree")
    if tree:
        for k in ("x86","arm","rv","graphs","profiles"):
            if k in tree:
                tree[k]=unit(tree[k])
        for flags in tree["files"].values():
            for i,v in enumerate(flags):
                flags[i]=unit(v)
    return data


def write_view(app,output,data,lines,sources,library):
    tokens={"STYLE":(app/"style.css").read_text(),"ENGINE":(app/"engine.js").read_text(),
            "RELEASE":(app/"release.js").read_text(),"CLIENT":(app/"client.js").read_text(),
            "LIBRARY":library,"DATA":packed(canon(data)),"LINES":lines,"SOURCES":sources}
    used=set()
    with output.open("w") as out:
        for i,part in enumerate(re.split(r"\{\{([A-Z]+)\}\}",(app/"index.html").read_text())):
            if not i%2:
                out.write(part)
            else:
                if part not in tokens or part in used:
                    raise ValueError("unexpected template field "+part)
                used.add(part)
                value=tokens[part]
                if isinstance(value,dict):
                    json.dump(value,out,separators=(",",":"))
                else:
                    out.write(value)
    if used!=set(tokens):
        raise ValueError("missing offline data")
    print(output,output.stat().st_size,"bytes",len(data["files"]),"paths",len(sources),
          "distinct source versions and",len(lines),"line maps",flush=True)


def catalog(root, src, default, cache, output, titles=None, compact=None):
    records = ledger(root)
    if not records:
        raise ValueError("no registered build")
    app = ROOT / "app"
    cache.mkdir(parents=True, exist_ok=True)
    ids = [r["build"] for r in records]
    if default not in ids:
        raise ValueError("unavailable default build")
    jobs = cases()
    actions = read(root / "config/actions.json")
    release = load_gz(root / "config/release.json.gz")
    allfiles = sorted(set(release["files"]) | set(if_exists(root/"config/release-links.json",{})))
    files, symbols, immutable, source_paths = {}, {}, {}, {}
    symbols = defaultdict(int)
    builds = {}
    available = set()
    available_by_build = defaultdict(int)
    by_job = {}
    import deps
    graphs, configs = {}, {}
    import storage
    volumes=defaultdict(dict)
    for panel in storage.review(root,records):
        volumes[panel["build"]][panel["kind"]]=panel
    from zpanel import data as module_experiment,wider
    zram=module_experiment(root,records[ids.index("zpages")]) if "zpages" in ids else None
    from counter_panel import data as counter_study
    counters=counter_study(root) if (root/"results/counter-native.json").is_file() else None
    from line_panel import data as line_study
    line_history=line_study(root,records,src)
    from first_panel import data as first_appearances
    first_lines=first_appearances(root,records)
    if first_lines and (root/"models/entry-confidence/plan.json").exists():
        from confidence_panel import data as read_confidence
        first_lines["confidence"]=read_confidence(root,records)
    from collector_panel import data as scrape_study
    collector=scrape_study(root) if (root/"results/collector-transfer.json").is_file() else None
    from host_panel import data as host_study
    host_mix=host_study(root) if (root/"results/host-mix.json").is_file() else None
    from mix_panel import data as mix_study
    mixed=mix_study(root) if "fieldmix" in ids and (root/"results/fieldmix-matched.json").is_file() else None
    from scope_panel import data as scope_study
    entry_scope=scope_study(root) if (root/"results/entry-scope.json").is_file() else None
    from formatter_panel import data as formatter_study
    formatter=formatter_study(root) if (root/"results/formatter-kernel.json").is_file() else None
    from joint_panel import data as joint_study
    joint=joint_study(root,records[ids.index("joint")]) if "joint" in ids else None
    probes=read(root/"results/source-probes.json") if "armplus" in ids else None
    import linked_inputs
    linked_hashes={k:v for rec in records for k,v in rec["update"].get("linked_inputs",{}).items()}
    input_groups={}
    components={}
    if (root/"models/module-fit/policy.json").is_file():
        import module_fit
        for item in module_fit.review(root,records):
            focus="unseen_modules" if item["key"]=="broadbase" else "all"
            components[item["key"]]=dict(cohort=item["cohort"],scores=item["scores"][focus],
                modules=item["fresh_modules"] if focus=="unseen_modules" else item["modules"],
                objects=item["objects"],unresolved=item["unlinked"],policy=item["policy"])
    rankings={}
    if (root/"models/localizer/policy.json").is_file():
        import localizer
        for item in localizer.validate(root,records):
            rankings[item["build"]]={n:item[n] for n in ("scores","candidates_before","added","distinct","active","labels")}
            rankings[item["build"]]["examples"]={k:[localizer.describe(r) for r in samples]
                for k,samples in item["examples"].items()}
    if (root/"models/review/policy.json").is_file():
        import review_order
        for item in review_order.summary(root,records):
            rankings[item["key"]]["review"]={n:item[n] for n in ("phase","offers","errors","prior",
                "prior_errors","results","first_group","samples","excluded","forecasts","ledger")}
    for i, record in enumerate(records):
        key = record["build"]
        bit = 1 << i
        build, result, model = [root / folder / key for folder in ("builds","results","models")]
        spec = dict(actions.get(key, {}))
        m = identity(root, key)
        idx = load_gz(build / "index.json.gz")
        occurrence = Counter()
        for r in idx["symbols"]:
            row = tuple(r)
            symbols[(*row,occurrence[row])] |= bit
            occurrence[row] += 1
        for path, sha in idx["sources"].items():
            files.setdefault(path, {})[sha] = files.get(path, {}).get(sha, 0) | bit
            if sha not in source_paths:
                source_paths[sha] = (build / "source" / path if path in m["delta"] else src / path)
        roles = record["update"]
        if "spec" in roles and roles["spec"] != tag(spec):
            raise ValueError("action changed after learning " + key)
        stat = if_exists(result / "outcomes.json")
        unit = roles.get("tests")
        info = dict(id=key, bit=bit, title=spec.get("title", key.title()), spec=spec,
                    arch=m.get("arch","x86_64"), bootFile=m.get("boot_file","bzImage"),
                    reference=reference_build(key),
                    image=m["image"], elf=m["elf"], image_bytes=m["image_bytes"],
                    text=m["text"], text_bytes=m["text_bytes"], buildID=m["build_id"],
                    config=m["config"], functions=m["functions"], mapped=m["mapped"],
                    paths=m["mapped_paths"], objects=m["objects"], modules=m["modules"],
                    functionSizes=sum(r[3] for r in idx["symbols"] if not r[5]),
                    sourceCount=m["source_versions"], changed=m["changed"],
                    compiled=sorted(set(idx["compiled"].values())),
                    ledger=record["hash"], parent=roles.get("parent"), role=roles["role"],
                    unit=unit, order=record["number"], stats=stat,
                    coverage=if_exists(result / "coverage.json"),
                    lineCoverage=if_exists(result / "coverage-summary.json"),
                    compiler=if_exists(result / "compiler.json"),
                    audit=if_exists(root / "logs/validation" / key / "trial.json",{}).get("audit"))
        if "one_test" in roles:
            study=read(result/"one-test.json")
            design=read(model/"one-test/design.json")
            if tag(study)!=roles["one_test"] or tag(design)!=study["plan"] or study["outcomes"]!=tag(stat):
                raise ValueError("one-job study differs from ledger")
            info["oneTest"]=dict(study=study,plan=design)
            if "probe_guard" in roles:
                guarded=read(result/"probe-guard.json")
                if tag(guarded)!=roles["probe_guard"] or guarded["original"]!=tag(study):
                    raise ValueError("different donor sensitivity comparison")
                info["oneTest"]["guard"]=guarded
        if key in linked_hashes:
            import arm_inputs
            import rv_inputs
            resolver=arm_inputs if key in arm_inputs.KEYS else rv_inputs if key in rv_inputs.KEYS else linked_inputs
            details,primary=resolver.proof(root,key,m,idx)
            if tag(details)!=linked_hashes[key]:
                raise ValueError("unmatched supplemental module sources "+key)
            group=details["resolved"]
            if input_groups.setdefault(group,primary)!=primary:
                raise ValueError("ambiguous component evidence")
            info["componentId"]=group
            info["generated"]={p:Path(v).stem for p,v in details["inputs"].items()}
            info["extraPaths"]=details["additional"]
            info["sourceCount"]+=len(info["extraPaths"])
            info["partCount"]=details["parts"]
            for p,target in details["inputs"].items():
                h=Path(target).stem
                files.setdefault(p,{})[h]=files.get(p,{}).get(h,0)|bit
                source_paths.setdefault(h,root/target)
            del primary
        if key=="joint":
            import zramguest
            original=builds["zpages"]
            if (not joint or joint["proof"]["inherited"]!=linked_hashes["zpages"] or
                    m["modules"]!=original["modules"] or m["image"]!=builds["broadopt"]["image"]):
                raise ValueError("wrong parent for the combined system")
            for field in ("componentId","generated","extraPaths","partCount"):
                info[field]=original[field]
            info["sourceCount"]+=len(info["extraPaths"])
            for p,h in info["generated"].items():
                files[p][h]|=bit
            rows=zramguest.sources(idx["symbols"])
            traced=joint["observed"]["traces"][key]
            calls={}
            for case,hits in traced["trace"].items():
                for n,c in hits.items():
                    calls.setdefault(n,dict(**rows[n],hits={}))["hits"][case]=c
            info["jointTrace"]=dict(modules=zramguest.PATHS,functions=calls,trial=traced["trial"])
        if m["config"] not in configs:
            configfile = config_name(key)
            configs[m["config"]] = deps.settings(root/"config"/configfile)
        if (root/"dependencies"/(key+".json")).is_file():
            info["deps"],_ = deps.verify(root,key,graphs)
        if key == "base":
            info["title"] = "Original Linux"
        if key == "coverage":
            info["title"] = "Coverage build"
        if zram and key in zram["traces"]:
            info["ramTrace"]=dict(modules=zram["loaded"],**zram["traces"][key])
        if key=="broadopt":
            proof=read(result/"wide-proof.json")
            control=read(result/"source-comparison.json")
            if (proof["after"]!=m["image"] or tag(proof)!=roles["wide"] or
                    tag(control)!=roles["source_control"]):
                raise ValueError("wide control differs")
            info["wide"]=dict(proof=proof,comparisons={k:{n:s[n] for n in
                ("all","kernel_plus_user","holdout","review")} for k,s in control.items()})
        if key=="adapted":
            info["retrained"]=read(result/"refresh.json")
            info["trainingControl"]=read(result/"paired-refresh.json")
            if (info["retrained"]["after"]!=m["image"] or tag(info["trainingControl"])!=roles["retrain_comparison"]):
                raise ValueError("different training comparison")
        if titles and key in titles:
            info["title"] = titles[key]
        if (result / "fields.json.gz").is_file():
            raw = load_gz(result / "fields.json.gz")
            seen = sorted(set().union(*(v.keys() for v in raw["counts"].values())))
            by_job[key] = {name:[raw["counts"][j["id"]].get(name,0) for j in jobs] for name in seen}
            info["unlocated"] = sorted(set(seen) - set(raw["loc"]))
            if key == "base":
                available.update(raw["available"])
            for name in raw["available"]:
                available_by_build[name] |= bit
        patch = root / "patches" / (key + ".patch")
        info["patch"] = patch.read_text() if patch.is_file() else ""
        receipt=root/"results/hardware/validation"/(key+".json")
        if receipt.is_file():
            info["devices"]=read(receipt)
            if info["devices"]["image"]!=m["image"]:
                raise ValueError("different device validation image")
        if key in volumes:
            info["storage"]=volumes[key]
        if key in components:
            info["moduleRank"]=components[key]
        if key in rankings:
            info["ranker"]=rankings[key]
        if roles.get("loadable"):
            info["loadable"]=read(root/"results/loadable"/(key+".json"))
            if (tag(info["loadable"])!=roles["loadable"] or info["loadable"]["image"]!=m["image"]
                    or not set(info["loadable"]["loaded"].values()).issubset(m["modules"])):
                raise ValueError("unmatched module proof "+key)
        info["models"] = {}
        for name in ("plan", "early", "training", "forecast", "released"):
            p = model / (name + ".json")
            if p.exists():
                x = read(p)
                info["models"][name] = {k:v for k,v in x.items() if k not in ("A","labels","order")}
        locations=root/"analysis/locations"/(key+".json")
        if locations.is_file():
            track=read(locations)
            delta=root/"models/locations"/(key+".json.gz")
            if track["ledger"]!=record["hash"] or track["model_file"]!=digest(delta):
                raise ValueError("different source association model")
            info["pathModel"]={k:v for k,v in track.items() if k!="wrong_paths"}
        plan=root/"analysis/file-jobs"/(key+".json")
        if plan.exists():
            ranks=read(plan)
            if (ranks["ledger"]!=record["hash"] or ranks["profile"]!=digest(result/"fields.json.gz")
                    or ranks["build"]!=key or ranks["train"]!=[j["id"] for j in jobs if j["split"]=="train"]):
                raise ValueError("different workload ranking inputs")
            info["fileJobs"]=ranks["files"]
        neighbors=root/"analysis/neighbors"/(key+".json")
        if neighbors.is_file():
            from pathbook import unique
            metrics=read(neighbors)
            frozen=root/"models/neighbors"/(key+".json.gz")
            if metrics["ledger"]!=record["hash"] or metrics["frozen"]!=digest(frozen):
                raise ValueError("different source prediction record")
            order=load_gz(frozen)
            names=sorted(unique(idx["symbols"])[0])
            if order["identities"]!=tag(names):
                raise ValueError("different identity order")
            from reliability import group,local_path
            control=read(root/"analysis/reliability"/(key+".json"))
            if control["policy"]!=tag(read(root/"config/location-policy.json")) or control["ledger"]!=record["hash"]:
                raise ValueError("path filtering evidence differs")
            table={}
            selected=[]
            for j,answer,kind,l,r,*other in order["answers"]:
                if not answer and kind!="conflict":
                    continue
                mod,n=names[j]
                use=local_path(answer,m.get("arch","x86_64")) and control["prior"][group(kind)]["allow"]
                if use:
                    selected.append([j,answer])
                table.setdefault(mod,{})[n]=[answer,kind,names[l][1] if l is not None else "",
                                              names[r][1] if r is not None else "",use]
            if tag(selected)!=control["predictions"]:
                raise ValueError("first-seen file decisions differ")
            info["newNames"]=dict(metrics,byModule=table,control=control)
        analysis=root/"analysis"/key
        if (analysis/"binary.json").is_file():
            comparison=read(analysis/"binary.json")
            detected=read(analysis/"anchors.json")
            if (comparison["after"]!=m["image"] or detected["compilation"]!=tag(comparison)
                    or comparison["before"]!=builds[info["reference"]]["image"]):
                raise ValueError("compiler delta is stale")
            entries=comparison.pop("entries")
            entries.sort(key=lambda a:(-int(a["changed_source"] or bool(a.get("header_dependency"))),
                            -abs((a["after"] or 0)-(a["before"] or 0)),a["name"]))
            info["differences"]=dict(**comparison,entries=entries[:50],selected=detected["selected"],
                                    retrospective=detected.get("retrospect"))
        bands=root/"analysis/residuals"/(key+".json")
        if bands.is_file():
            info["bands"]=read(bands)
            if info["bands"]["ledger"]!=record["hash"] or info["bands"]["outcome"]!=tag(stat):
                raise ValueError("wrong error estimates")
        replay=root/"analysis/budgets"/(key+".json")
        if replay.is_file():
            info["budget"]=read(replay)
            if info["budget"]["ledger"]!=record["hash"] or len(info["budget"]["rows"])!=26:
                raise ValueError("budget curve for another revision")
        if (analysis/"history.json").is_file():
            info["history"]=read(analysis/"history.json")
            if info["history"]["ledger"]!=record["hash"]:
                raise ValueError("history mismatch")
        app_file=root/"results/applications"/key/"scores.json"
        if app_file.is_file():
            report=read(app_file)
            lock=read(root/"models/applications"/key/"forecast.json")
            memory=read(root/"models/applications"/key/"released.json")
            if lock["ledger"]!=record["hash"] or tag(lock)!=report["forecast"] or memory["evaluation"]!=tag(report):
                raise ValueError("separate application model is stale")
            info["applications"]=dict(**report,predictions=lock["cases"],labels=len(memory["labels"]),
                                      donor_count=len(lock["labels"]))
        local=result/"inline.json"
        if local.exists():
            opts=read(local)
            param=read(root/"models/locality/plan-compiler.json")
            if opts["plan"]!=tag(param):
                raise ValueError("different inlining budget")
            info["inline"]=dict(accepted=opts["accepted"],units={e["object"]:param["units"][e["object"]]
                        for e in opts["units"] if e["status"]=="applied"})
        directory=Path("exporter") if key=="stack" else Path("exporter")/key
        if (root/"results"/directory/"scores.json").is_file():
            info["exporter"]=read(root/"results"/directory/"scores.json")
            external=read(root/"models"/directory/"forecast.json")
            if key!="stack":
                final=read(root/"models"/directory/"released.json")
                first=read(root/"models/applications"/key/"released.json")
                if (external["teacher"]!=tag(first) or final["evaluation"]!=tag(info["exporter"])
                        or len(final["labels"])!=len(external["labels"])+3):
                    raise ValueError("different service update")
                info["exporter"]["released"]=len(final["labels"])
            if (external["candidate"]!=m["image"] or info["exporter"]["forecast"]!=tag(external)):
                raise ValueError("different Prometheus kernel")
        if (root/"results/postgres/panel.json").is_file():
            panel=read(root/"results/postgres/panel.json")
            if key=="base":
                info["databaseComparisons"]=panel["comparisons"]
            elif key in panel["scores"]:
                score=read(root/"results/postgres"/key/"scores.json")
                pred=read(root/"models/postgres"/key/"forecast.json")
                learned=read(root/"models/postgres"/key/"released.json")
                lock=read(root/"models/postgres/lock.json")
                if (score["lock"]!=tag(lock) or panel["lock"]!=tag(lock) or
                    pred["ledger"]!=record["hash"] or pred["candidate"]!=m["image"] or
                    tag(pred)!=score["forecast"] or tag(pred)!=lock["forecasts"][key] or
                    len(pred["train"])!=45 or
                    tag(score)!=panel["scores"][key] or learned["evaluation"]!=tag(score) or
                    len(learned["train"])!=49 or learned["teacher"]!=pred["teacher"]):
                    raise ValueError("database learning record differs")
                info["postgres"]=dict(**score,released=len(learned["train"]))
        control={"plainopt":"entry-apps","broadopt":"wide-apps"}.get(key)
        if control and (root/"results"/control).is_dir():
            info["controlApps"]={}
            for name in ("applications","exporter","postgres"):
                path=root/"results"/control/(name+".json")
                if not path.is_file():
                    continue
                panel=read(path)
                teacher=root/"models"/control/name
                locked=read(teacher/"forecast.json")
                released=read(teacher/"released.json")
                if (panel["forecast"]!=tag(locked) or panel["image"]!=m["image"] or
                    panel["reference"]!=builds[info["reference"]]["image"] or
                    tag(panel)!=released["evaluation"] or len(released["labels"])!=len(locked["order"])):
                    raise ValueError("different configuration control comparison")
                info["controlApps"][name]=panel
        builds[key] = info
        print("packed", key, info["functions"], "function records", flush=True)
    extra_file=root/"results/exporter/fields.json.gz"
    if extra_file.is_file():
        addon=load_gz(extra_file)
        ext=if_exists(root/"results/exporter/coverage.json")
        if ext["image"]!=builds["base"]["image"]:
            raise ValueError("different reference kernel")
        regular=load_gz(root/"results/base/fields.json.gz")
        names=["netprobe","hostprobe","fullprobe"]
        allnames=set().union(*(addon["counts"][k] for k in names))
        found={k:[addon["counts"][n].get(k,0) for n in names] for k in sorted(allnames)
               if k in addon["loc"]}
        other=set(by_job["base"])
        only=sorted(set(found)-other,key=lambda f:(-sum(found[f]),f))
        novel=set(addon["loc"][f][0] for f in found)-set(p[0] for p in regular["loc"].values())
        builds["base"]["exportTrace"]=dict(coverage=ext,cases=names,hits=found,new=only,
                                          addedFiles=sorted(novel))
    extra_file=root/"results/applications/fields.json.gz"
    if extra_file.is_file():
        from appuser import JOBS
        from applications import TITLES
        addon=load_gz(extra_file)
        ext=read(root/"results/applications/coverage.json")
        if ext["image"]!=builds["base"]["image"]:
            raise ValueError("different original trace")
        regular=load_gz(root/"results/base/fields.json.gz")
        names=list(JOBS)
        allnames=set().union(*(addon["counts"][k] for k in names))
        found={k:[addon["counts"][n].get(k,0) for n in names] for k in sorted(allnames)
               if k in addon["loc"]}
        only=sorted(set(found)-set(regular["loc"]),key=lambda f:(-sum(found[f]),f))
        novel=set(addon["loc"][f][0] for f in found)-set(p[0] for p in regular["loc"].values())
        builds["base"]["appTrace"]=dict(coverage=ext,cases=names,titles=TITLES,hits=found,new=only,
                                         addedFiles=sorted(novel))
    file=root/"results/postgres/fields.json.gz"
    if file.is_file():
        from pguser import JOBS as PG, TITLES as PG_TITLES
        addon=load_gz(file)
        ext=read(root/"results/postgres/coverage.json")
        if ext["image"]!=builds["base"]["image"]:
            raise ValueError("different original database kernel")
        if (root/"models/postgres/lock.json").is_file():
            proof=read(root/"models/postgres/stack/forecast.json")
            if tag(addon)!=proof["measurements"]:
                raise ValueError("different database trace")
        names=list(PG)
        old=set()
        prior=set()
        for suffix in ("base","applications","exporter"):
            earlier=load_gz(root/("results/"+suffix+"/fields.json.gz"))
            for job,counts in earlier["counts"].items():
                if job!="noop":
                    hits=set(counts).intersection(earlier["loc"])
                    old.update(hits)
                    prior.update(earlier["loc"][f][0] for f in hits)
        words=set().union(*(addon["counts"][n] for n in names))
        found={f:[addon["counts"][n].get(f,0) for n in names] for f in sorted(words) if f in addon["loc"]}
        only=sorted(set(found)-old,key=lambda f:(-sum(found[f]),f))
        novel=set(addon["loc"][f][0] for f in found)-prior
        builds["base"]["postgresTrace"]=dict(coverage=ext,cases=names,titles=PG_TITLES,hits=found,new=only,
                                               addedFiles=sorted(novel),mappedFiles=len({addon["loc"][f][0] for f in found}))
    hw=root/"results/hardware"
    if (hw/"union.json").exists() and "coverage" in builds:
        record=read(hw/"union.json")
        addon=load_gz(hw/"fields.json.gz")
        if record["image"]!=builds["coverage"]["image"] or record["baseline"]!=builds["base"]["devices"]["trace"]:
            raise ValueError("hardware image mismatch")
        names=record["cases"]
        found={k:[addon["counts"][n].get(k,0) for n in names] for k in addon["loc"]}
        extra=sorted(record.pop("new_trace_names"),key=lambda f:(-sum(found[f]),f))
        builds["base"]["deviceTrace"]=dict(**record,new=extra,hits=found)
    sources = {}
    for sha, path in source_paths.items():
        c = cache / (sha + ".b64")
        if not c.exists():
            raw = path.read_bytes()
            if hashlib.sha256(raw).hexdigest() != sha:
                raise ValueError(str(path))
            c.write_text(packed(raw))
        value = c.read_text()
        if hashlib.sha256(gzip.decompress(base64.b64decode(value))).hexdigest() != sha:
            raise ValueError("source cache is not authentic " + sha)
        sources[sha] = value
    measured = root / "results/coverage/line-counts.json.gz"
    lines = {}
    if measured.is_file() and "coverage" in builds:
        for p, rows in load_gz(measured).items():
            if p in release["files"]:
                sha = release["files"][p][1]
                lines[p] = [sha, packed(canon(rows))]
    if "deviceTrace" in builds["base"]:
        for mode in ("io","boot"):
            sheet=load_gz(hw/mode/"line-counts.json.gz")
            if set(sheet)!=set(lines):
                raise ValueError("inconsistent coverage denominators")
            for p,recs in sheet.items():
                active=[v for v in recs if v[1] or v[3]]
                lines[p].append(packed(canon(active)) if active else "")
            del sheet
    reach = {}
    if (root/"results/exposure/summary.json").is_file() and "deviceTrace" in builds["base"]:
        import csv
        dest=root/"results/exposure"
        x=read(dest/"summary.json")
        if (x["image"]!=builds["coverage"]["image"] or
                any(digest(dest/n)!=v for n,v in x["tables"].items())):
            raise ValueError("different multi-panel coverage")
        reach=dict(total=x["total"],files=x["files"],reached=x["files_hit"],
                   panels=x["labels"],units=x["units"],byPath={},byArea={})
        for path,key,out in [("files","path","byPath"),("subsystems","subsystem","byArea")]:
            with (dest/(path+".csv")).open() as handle:
                for record in csv.DictReader(handle):
                    reach[out].setdefault(record[key],{})[record["metric"]]=[
                        int(record[m]) for m in ["measurable","union",*x["labels"]]]
        for panel in x["labels"][3:]:
            sheet=load_gz(root/"results/extended"/panel/"line-counts.json.gz")
            if set(sheet)!=set(lines):
                raise ValueError("different application coverage denominator")
            for p,recs in sheet.items():
                active=[v for v in recs if v[1] or v[3]]
                lines[p].append(packed(canon(active)) if active else "")
            del sheet
    archive = root/"config/library.json.gz"
    library = load_gz(archive) if archive.exists() else {}
    if library and (library["meta"]["source"] != release["sha256"] or
            sorted(list(library["files"])+list(library["links"])) != allfiles):
        raise ValueError("different release library")
    tree = root/"results/tree.json.gz"
    mapping=load_gz(tree) if tree.exists() else None
    if mapping and (mapping["keys"]!=ids or mapping["ledger"]!=records[-1]["hash"] or
                    mapping["source"]!=release["sha256"]):
        raise ValueError("different path inventory")
    matched=if_exists(root/"results/comparisons.json")
    if matched and (matched["ledger"]!=records[-1]["hash"] or
                    tag(matched)!=read(root/"results/summary.json").get("matched")):
        raise ValueError("matched comparisons from a different experiment")
    from graph_pack import portable
    # Only the viewer uses the lossless gap representation. The ledger and
    # training code retain the full original Kbuild graph.
    for h in list(graphs):
        graphs[h]=portable(graphs[h])
    data = dict(schema=1, release=release["release"], releaseHash=release["sha256"],
                tree=mapping, matched=matched, zram=zram, joint=joint, probes=probes, counters=counters,
                formatter=formatter,lineTransfer=line_history,firstLines=first_lines,collector=collector,entryScope=entry_scope,mixed=mixed,hostMix=host_mix,
                wideLines=wider(root,release,builds,lambda v:packed(canon(v))),
                pilotLines=wider(root,release,builds,lambda v:packed(canon(v)),"broadpilot"),
                diagnostics=if_exists(root/"results/broadcov/diagnostics.json") if "broadcov" in ids else None,
                procSchema=if_exists(root/"analysis/contracts/comparison.json") if "broadbase" in ids else None,
                library=library.get("meta"),
                inventory=allfiles, ids=ids, default=default, builds=builds, jobs=jobs,
                componentInputs=input_groups,
                depGraphs=graphs, settings=configs, reach=reach or None,
                files=files, symbols=[[*r[:-1],mask] for r,mask in sorted(symbols.items())],
                available=sorted(available), traceable=available_by_build, hits=by_job, ledger=records[-1]["hash"],
                summary=if_exists(root / "results/summary.json",{}))
    for key, info in builds.items():
        mapped = [r for r in data["symbols"] if r[6] & info["bit"]]
        if len(mapped) != info["functions"] or sum(bool(r[1]) for r in mapped) != info["mapped"]:
            raise ValueError("symbol coverage lost")
    attached=base64.b64encode(archive.read_bytes()).decode() if library else ""
    if compact and compact.resolve()==output.resolve():
        raise ValueError("use a separate output name for the compact edition")
    # Keep exact Python integers for all mapping and filtering above.
    cropped=compact_sources(data,sources,release) if compact else None
    web_masks(data)
    write_view(app,output,data,lines,sources,attached)
    if compact:
        edition=dict(included=len(cropped),versions=len(sources))
        write_view(app,compact,dict(data,compact=edition),lines,cropped,attached)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("src", type=Path)
    ap.add_argument("default")
    ap.add_argument("cache", type=Path)
    ap.add_argument("--root", type=Path, default=ROOT)
    ap.add_argument("--output", type=Path, default=ROOT / "Kernel-Lens-Systems.html")
    ap.add_argument("--compact", type=Path, help="also build an edition with source on demand")
    catalog(**vars(ap.parse_args()))
