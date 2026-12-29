#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Account for the boot-only pilot, the diagnostic controls and their measured scope."""
import re

from broad_coverage import MAIN,PILOT
from deps import settings
from surface import ROOT,digest,load_gz,read,save,tag,trial

CHANGES=("IOMMU_DEBUGFS","AMD_IOMMU_DEBUGFS","INTEL_IOMMU_DEBUGFS","DMAR_DEBUG","DMAR_PERF")
REMOVED=("drivers/iommu/amd/debugfs.o","drivers/iommu/intel/debugfs.o",
         "drivers/iommu/intel/perf.o","drivers/iommu/iommu-debugfs.o")
FILE="results/broadcov/diagnostics.json"


def difference(a,b):
    return {k:[a.get(k),b.get(k)] for k in sorted(set(a)|set(b)) if a.get(k)!=b.get(k)}


def configuration(root=ROOT):
    pairs=[]
    for label in ("source","config"):
        old,new=[getattr(group,label) for group in (PILOT,MAIN)]
        a,b=settings(root/old),settings(root/new)
        diff=difference(a,b)
        if (set(diff)!={"CONFIG_"+k for k in CHANGES} or
                any(x!="y" or y not in ("n",None) for x,y in diff.values()) or
                a.get("CONFIG_OF_UNITTEST")!="n" or b.get("CONFIG_OF_UNITTEST")!="n"):
            raise ValueError("unrelated diagnostic configuration change")
        pairs.append(diff)
    if pairs[0]!=pairs[1]:
        raise ValueError("diagnostic flag differences do not agree")
    return pairs[0]


def boot_fixture(root=ROOT):
    # This directory is present only in the original run. A fresh lab does not
    # generate unsuccessful boots merely to reproduce the initial exclusions.
    original=root/"rejected/broad-startup-01"
    if not (original/"no-device.txt").exists():
        return None
    for old,updated in (("broad.config",PILOT.source),("broadcov.config",PILOT.config)):
        changes=difference(settings(original/old),settings(root/updated))
        if changes!={"CONFIG_OF_UNITTEST":["y","n"]}:
            raise ValueError("unrelated pilot configuration change")
    text=(original/"no-device.txt").read_text()
    result=re.findall(r"### dt-test ### end of unittest - (\d+) passed, (\d+) failed",text)
    if (len(result)!=1 or int(result[0][1])!=1 or "No test PCI device been found" not in text or
            "WARNING:" not in text):
        raise ValueError("different reason for rejecting the boot")
    offboard=original/"arm64"
    auxiliary={}
    for case,expected in (("generic",(380,3)),("described",(388,0))):
        serial=(offboard/(case+".txt")).read_text()
        counts=re.findall(r"### dt-test ### end of unittest - (\d+) passed, (\d+) failed",serial)
        kt=re.findall(r"^# Totals: pass:(\d+) fail:0 skip:0 total:\1$",serial,re.M)
        if counts!=[tuple(map(str,expected))] or len(kt)!=5 or sum(map(int,kt))!=93:
            raise ValueError("different endpoint evidence "+case)
        text=(offboard/(case+"-summary.txt")).read_text()
        stats={}
        for label,number in (("EXPECT not found",5),("missing EXPECT begin",4),("unittest FAIL",expected[1])):
            if re.findall(r"^\*\* +"+re.escape(label)+r" +: +(\d+)$",text,re.M)!=[str(number)]:
                raise ValueError("different auxiliary diagnostic "+label)
            stats[label]=number
        auxiliary[case]=dict(passed=expected[0],failed=expected[1],kunit=sum(map(int,kt)),messages=stats)
    return dict(passed=int(result[0][0]),failed=int(result[0][1]),
                kernel=read(original/"build.json")["image"],log=digest(original/"no-device.txt"),
                arm64=auxiliary,fixture_image=(offboard/"Image.sha256").read_text().split()[0])


def hits(root,key):
    base=root/"results"/key
    doc=read(base/"coverage-summary.json")
    table=load_gz(base/"line-counts.json.gz")
    paths={p:{ln for ln,count,_,_ in rows if count>0} for p,rows in table.items()}
    if (doc["hit_lines"]!=sum(len(v) for v in paths.values()) or
            doc["lines"]!=sum(len(v) for v in table.values()) or doc["files"]!=len(table)):
        raise ValueError("invalid pilot coverage summary")
    return doc,paths


def pairing(root=ROOT,write=False):
    answers={}
    compiled={}
    for group in (PILOT,MAIN):
        key=group.key
        image=read(root/"builds"/key/"build.json")
        index=load_gz(root/"builds"/key/"index.json.gz")
        if tag(index)!=image["index_hash"] or digest(root/group.config)!=image["config"]:
            raise ValueError("unmatched diagnostic image")
        compiled[key]=index["compiled"]
        if "drivers/of/unittest.o" in compiled[key]:
            raise ValueError("stale startup object in measured image")
        results=[]
        for kind in ("kunit","train","panel"):
            job=trial(root,key,key+"/"+kind,"kunit" if kind=="kunit" else "coverage",
                      require_full=kind!="train")
            log=(root/"logs"/key/kind/"serial.txt").read_text()
            if "### dt-test ###" in log or ("IOMMU DebugFS SUPPORT HAS BEEN ENABLED" in log)!=(group==PILOT):
                raise ValueError("different boot diagnostics for "+key+" "+kind)
            if kind=="kunit":
                results.append(dict(passed=sorted(job["passed"]),skipped=sorted(job["skipped"])))
            else:
                results.append(dict(checks=job["checks"],cases=list(job["cases"]),
                                    runtime=job["runtime"],qemu=job["qemu_sha256"],firmware=job["firmware"]))
        answers[key]=results
    a,b=PILOT.key,MAIN.key
    if answers[a]!=answers[b]:
        raise ValueError("checks differ between instrumented guests")
    if (set(compiled[a])-set(compiled[b])!=set(REMOVED) or
            any(compiled[a].get(k)!=v for k,v in compiled[b].items())):
        raise ValueError("unexpected change in the compiled inputs")
    first,x=hits(root,a)
    last,y=hits(root,b)
    overlap=sum(len(x[p]&y[p]) for p in set(x)&set(y))
    report=dict(pilot=first,final=last,settings=configuration(root),dropped=list(REMOVED),
                common=overlap,only_pilot=first["hit_lines"]-overlap,
                only_final=last["hit_lines"]-overlap,attempt=boot_fixture(root),
                workloads=[len([k for k in r["cases"] if k!="noop"]) for r in answers[a][1:]],
                controls=[r["cases"].count("noop") for r in answers[a][1:]],outputs=tag(answers[a]))
    if write:
        save(root/FILE,report)
    if read(root/FILE)!=report:
        raise ValueError("different pilot comparison")
    return report
