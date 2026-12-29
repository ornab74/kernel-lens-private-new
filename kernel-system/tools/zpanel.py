#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Supply the offline viewer and report with the same checked module evidence."""
from surface import read,tag,load_gz
from zpages_check import CONTROL,KEY,MODULE,SOURCE
import zramdata as zd
import zramguest as guest


def data(root,entry=None):
    if entry is None:
        from learn import ledger
        entry=next(v for v in ledger(root) if v["build"]==KEY)
    u=entry["update"]
    dest=root/"results"/KEY
    results={k:read(dest/(name+".json")) for k,name in
             (("module","identity"),("outcomes","evaluation"),("traces","traces"),("binary","module"))}
    model=root/"models"/KEY
    results.update(forecast=read(model/"transfer.json"),model=read(model/"after.json"))
    if any(u.get(name)!=tag(doc) for name,doc in results.items()):
        raise ValueError("different module output")
    labels=u.get("native",{})
    if "native" not in labels or set(labels)-{"native","native-during-build"}:
        raise ValueError("missing or unknown classifier condition")
    results["native"]={name:read(dest/(name+".json")) for name in labels}
    if any(tag(v)!=labels[name] for name,v in results["native"].items()):
        raise ValueError("different native comparison")
    import zdrive
    results["mounted"]=zdrive.panel(root,u["mounted"])
    info=read(root/zd.MANIFEST)
    if (results["forecast"]["inputs"]!=tag(info) or
        results["forecast"]["design"]!=tag(zd.design()) or
        results["model"]["evaluation"]!=tag(results["outcomes"]) or
        results["outcomes"]["prediction"]!=tag(results["forecast"])):
        raise ValueError("different measurement or fit")
    for k,f in ((CONTROL,"baseline"),(KEY,"candidate")):
        b=read(root/"builds"/k/"build.json")
        if b["image"]!=u["image"] or b["modules"][MODULE]!=results["module"][f]:
            raise ValueError("different boot image or zram module")
    return dict(**results,boot=u["image"],source=SOURCE,path=MODULE,loaded=guest.PATHS,
                titles={k:v[1] for k,v in zd.JOBS.items()},
                files=info["files"],rows=info["catalog"]["rows"],retained=info["pruned"]["rows"])


def report(root,parts,table,fmt):
    doc=data(root)
    identity=doc["module"]
    rows=doc["outcomes"]
    groups=rows["groups"]
    real=groups["real"]["write"]["kernel"]
    full=real["change_pp"]
    parts+=["## Changing one loadable driver","",
            f"The zram driver detects pages containing one repeated word. [The patch](patches/zpages.patch) groups four adjacent comparisons in a loop. The first and last words still provide a quick rejection. The original and changed classifiers both passed {identity['checks']:,} checks covering five page sizes and two word widths.","",
            f"The original and edited modules ran with **the same boot image and debug ELF**. The zram module changed. The other {identity['unchanged']:,} modules were byte-identical. Identify the module itself to distinguish these two source contexts. KUnit ran on the shared kernel and provides no direct test of this module.","",
            f"Six file and database images gave a median change of **{fmt(full,3)}** in kernel instructions for direct writes across {rows['pairs']} matched pairs. The range was {fmt(max(real['runs']),3)} to {fmt(min(real['runs']),3)}. Excluding the mostly empty Ext4 volume gave {fmt(groups['without_volume']['write']['kernel']['change_pp'],3)}. All input pages were read back and compared byte for byte.",""]
    table(["Workload set","Write, kernel","Write, total","Read, kernel","Write pairs lower"],[
        [title,fmt(g["write"]["kernel"]["change_pp"],3),fmt(g["write"]["total"]["change_pp"],3),
         fmt(g["read"]["kernel"]["change_pp"],3),f"{g['write']['kernel']['lower']}/{rows['pairs']}"]
        for title,g in [("All six real images",groups["real"]),("Exclude Ext4",groups["without_volume"]),
                        ("Only images without uniform pages",groups["dense"]),("Synthetic controls",groups["controls"])]])
    table(["Input","Compressor","Uniform pages","Forecast","Kernel writes","Kernel reads"],[
        [v["title"],v["codec"],f"{v['same']:,} / {v['pages']:,}",fmt(v["predicted_pp"],3),
         fmt(v["write"]["kernel"]["change_pp"],3),fmt(v["read"]["kernel"]["change_pp"],3)]
        for v in sorted(rows["cases"].values(),key=lambda r:(r["control"],r["title"]))])
    parts+=[f"The initial SQLite catalog held {doc['rows']:,} regular Linux release files. The second write overwrote that zram device with a same-size database after deleting all but {doc['retained']:,} rows. The Ext4 image was mounted read-only in the guest and {doc['files']} file hashes were checked. The two final rows are controls and stay out of the real-image estimate.","",
            f"Four generated probes supplied three paired observations each. The linear model estimated changes in write cost from the original count, page count, last-word matches and the number of loop iterations removed. Before learning the six file and database labels it missed by {rows['mae_pp']:.3f} percentage points on average. Assuming no change missed by {rows['zero_mae_pp']:.3f} points. The updated fit includes all {len(doc['model']['order'])} inputs, including both controls.","",
            "The counts cover direct 64 KiB transfers with a shorter final request when necessary. Initialization, readback checking and mounting lie outside those intervals. The profile boots ran separately. Sparse storage can give a different result from dense application data. No application runtime or memory gain follows directly from this measurement.","",
            "[Raw pairs](results/zpages/matched.csv) · [Original and changed module IDs](results/zpages/identity.json) · [Function traces](results/zpages/traces.json) · [Frozen forecasts](models/zpages/transfer.json) · [Scored observations](results/zpages/evaluation.json)",""]

    mounted_report(doc["mounted"],parts,table,fmt)
    parts+=["### Extracted function on the build host","",
            "This is a separate userspace C measurement of the two page classifiers. It excludes the driver, compression and kernel I/O. Negative changes mean less thread CPU time. Equal-code controls repeat the original function twice under the same scheduling and memory conditions.",""]
    acc=[]
    for label,item in doc["native"].items():
        n=item["groups"]
        real=n["real"]
        acc.append([f"[{item['condition'].capitalize()}](results/zpages/{label}.json)",
                    fmt(-real["cost_pct"],2),fmt(-n["without_volume"]["cost_pct"],2),
                    fmt(-n["no_uniform"]["cost_pct"],2),
                    f"{real['faster']}/{real['paired']}",
                    f"{real['absolute_control_pct']:.2f}%",
                    f"{item['error_ns_page']:.2f} / {item['zero_ns_page']:.2f}"])
    table(["Host condition","All six","Exclude Ext4","No uniform pages",
           "Faster pairs","Median absolute equal-code change","Error vs no change (ns/page)"],acc)
    parts+=["Each comparison combines eight rounds in each of two opposite link orders. The last column scores a separate linear fit on four generated patterns, frozen before collecting the six real observations. Small changes near the equal-code variation are inconclusive. Treat the full-driver comparison above as the kernel result. The isolated CPU figures cannot predict application latency.","",
            "[C harness](tests/zram-host.c) · [Timing protocol](tools/native_pages.py) · [Host predictions](models/zpages/native-predictions.json) · [Final host fit](models/zpages/native-after.json)",""]


def mounted_report(mounted,parts,table,fmt):
    from statistics import median
    out=mounted["observed"]
    plan=mounted["plan"]
    preds=mounted["prediction"]["forecasts"]
    def row(title,item,key=None):
        k=item["kernel"]
        noise=median(abs(x) for x in item["control"]["kernel"]["runs"])
        return [title,fmt(preds["patterns"][key],3) if key in preds["patterns"] else "—",
                fmt(preds["updated"][key],3) if key in preds["updated"] else "—",
                fmt(k["change_pp"],3),fmt(item["total"]["change_pp"],3),
                f"{k['lower']}/{out['pairs']}",f"{noise:.3f}%"]
    overall=out["groups"]["all"]
    others=out["groups"]["other"]
    parts+=["### What reaches a mounted filesystem?","",
            f"Five jobs ran on a journaled Ext4 filesystem backed by zram. Across {out['pairs']} fresh groups the median change was **{fmt(overall['kernel']['change_pp'],3)} in kernel instructions** and {fmt(overall['total']['change_pp'],3)} with userspace included. Excluding the full image copy left {fmt(others['kernel']['change_pp'],3)} in the kernel.","",
            "Each group used three boots. A second copy of the original driver measured ordinary run-to-run changes against the same reference. The last column shows the median absolute change in that comparison. A small result close to the control is inconclusive.",""]
    table(["Application operation","Four-pattern forecast","After direct transfers","Kernel","With userspace","Kernel lower","Original vs original"],
          [row(v["title"],v,k) for k,v in out["cases"].items()]+
          [row("All five",overall),row("Exclude full image copy",others)])
    errors=out["mae_pp"]
    pages=plan["fields"]
    parts+=[f"The two copies produced the same file after a read-only remount. One submitted {pages['za_disk']['pages']:,} data blocks. The other skipped all-zero blocks and submitted {pages['zb_sparse']['pages']:,}. Treat the difference between copy methods separately from the change of driver. SQLite committed a real deletion. The guest checked every retained row, the index query and database integrity. Git repacked its objects and passed a full integrity check after remount.","",
            f"The four generated patterns gave {errors['patterns']:.3f} percentage points of mean absolute error across four file operations. Learning from all twelve direct transfers gave {errors['updated']:.3f} points, versus {errors['zero']:.3f} for no change. This tests transfer to new operations on reused input data. Only the original driver provided the application baselines. The model withheld a Git forecast because its generated object files were unknown. The final fit contains {len(mounted['updated']['order'])} labels.","",
            "[All mounted observations](results/zpages/mounted.csv) · [Forecasts](models/zpages/mounted-predictions.json) · [Traces and results](results/zpages/mounted.json) · [Updated model](models/zpages/mounted-after.json) · [Application commands](guest/zdrive-job.sh)",""]


def wider(root,release,builds,pack,key="broadcov"):
    if key not in builds:
        return None
    folder=root/"results"/key
    sheet=load_gz(folder/"line-counts.json.gz")
    summary=read(folder/"coverage-summary.json")
    if summary!=builds[key]["lineCoverage"] or summary["image"]!=builds[key]["image"]:
        raise ValueError("incorrect wide measurement")
    seen=total=0
    rows={}
    for path,events in sheet.items():
        if path not in release["files"]:
            raise ValueError("not a release path "+path)
        run=sum(row[1]>0 for row in events)
        total+=len(events)
        seen+=run
        rows[path]=[release["files"][path][1],pack(events),run,len(events)]
    if (total,seen,len(rows))!=(summary["lines"],summary["hit_lines"],summary["files"]):
        raise ValueError("different line or file counts")
    return rows
