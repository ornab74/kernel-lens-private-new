#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Independently check interval boundaries and report all accepted measurement boots."""
from collections import defaultdict
from statistics import median
from pathlib import Path
from run import validate
from surface import ROOT, read, tag, digest, rfloat


def inspect(path):
    trial=read(path)
    if trial["mode"]!="measure" or trial["cpus"]!=1 or list(trial["cases"])[0]!="noop":
        raise ValueError("missing initial control at "+str(path))
    folder=path.parent
    for filename in ("counters.csv","serial.txt"):
        if digest(folder/filename)!=trial["artifacts"][filename]:
            raise ValueError("different raw measurement "+str(folder))
    recorded=validate((folder/"serial.txt").read_text(errors="replace"),
                      list(trial["cases"]),"measure",folder)
    if any(trial.get(k)!=data for k,data in recorded.items()):
        raise ValueError("stored and parsed intervals differ")
    return trial


class TrialBuilds:
    """Identify a measured system even when two builds share a boot image."""
    def __init__(self,root,rows):
        self.root=root
        self.images={}
        self.boot_only=defaultdict(list)
        self.expected={}
        for row in rows:
            k=row["build"]
            image=row["update"]["image"]
            self.images[k]=image
            if row["update"]["role"]!="module":
                self.boot_only[image].append(k)

    def labels(self,trial):
        image=trial["image"]
        k=trial.get("build")
        if trial.get("suite") not in ("zram-ext4","zram-joint"):
            names=self.boot_only.get(image)
            if not names or k is not None or "modules" in trial:
                raise ValueError("unexpected boot identity or module evidence")
            return names
        if not k or self.images.get(k)!=image:
            raise ValueError("mounted boot does not match the selected revision")
        if k not in self.expected:
            from zramguest import PATHS
            folder=self.root/"builds"/k
            meta=read(folder/"build.json")
            required={name:meta["modules"][p]["sha256"] for name,p in PATHS.items()}
            if meta["image"]!=image or any(digest(folder/"modules"/p)!=required[n] for n,p in PATHS.items()):
                raise ValueError("mounted binary changed")
            self.expected[k]=required
        if trial.get("modules")!=self.expected[k]:
            raise ValueError("different mounted module set")
        return [k]


def formatter_exclusion(root,group,accepted,strict=False):
    """Validate a counted group even when the runner refused to write a trial."""
    from formatter_transfer import SEQUENCE, LOG, LOCK, PRIOR, POLICY
    from run import cases
    import re
    label=re.fullmatch(r"formatter-g(\d{2})-marker-\d{2}",group.name)
    if not label or not 1<=int(label[1])<=len(SEQUENCE):
        raise ValueError("unknown excluded formatter group")
    order=SEQUENCE[int(label[1])-1]
    guests=[f"group-{label[1]}-{key}" for key in order]
    dirs={p.name for p in group.iterdir() if p.is_dir()}
    if not dirs or dirs!=set(guests[:len(dirs)]):
        raise ValueError("excluded boots do not follow the submission order")
    files={"run.log"}
    for name in dirs:
        files.update({name+"/serial.txt",name+"/counters.csv"})
        if (group/name/"trial.json").exists():
            files.add(name+"/trial.json")
    lines=(group/"SHA256SUMS").read_text().splitlines()
    if sorted(lines)!=sorted(digest(group/p)+"  ./"+p for p in files):
        raise ValueError("different excluded formatter evidence")
    text=(group/"run.log").read_text()
    if not all(tag(read(root/r)) in text for r in (POLICY,PRIOR,LOCK)):
        raise ValueError("different forecast before rejected attempt")
    selected=[c["id"] for c in cases()]
    accepted_tags={tag(doc) for doc in accepted.values()}
    bad=[]
    for name,key in zip(guests,order):
        rel=LOG+"/"+name
        if strict and rel not in accepted:
            raise ValueError("replacement group incomplete")
        if name not in dirs:
            continue
        original=group/name
        if (original/"trial.json").is_file():
            doc=inspect(original/"trial.json")
            if (doc["image"]!=read(root/"builds"/key/"build.json")["image"]
                    or list(doc["cases"])!=selected or tag(doc) in accepted_tags):
                raise ValueError("reused or misidentified excluded boot")
        else:
            try:
                validate((original/"serial.txt").read_text(errors="replace"),selected,"measure",original)
            except ValueError as exc:
                msg=str(exc)
                if not msg.startswith(("marker interval","instruction volume","implausibly small")) or msg not in text:
                    raise
                bad.append([name,msg])
            else:
                raise ValueError("counter check did not reproduce the rejection")
    if not bad:
        raise ValueError("missing failed measurement")
    return dict(folder=group.name,excluded=len(dirs),reasons=bad,group=int(label[1]),
                scheduled=len(order),experiment="formatter",forecast=tag(read(root/LOCK)))


def review(root=ROOT,strict=False):
    verified={}
    stats=defaultdict(list)
    rejected=[]
    import json
    names=TrialBuilds(root,(json.loads(x) for x in (root/"models/ledger.jsonl").read_text().splitlines()))
    versions=set(names.images.values())
    if strict:
        for path in (root/"logs").rglob("counters.csv"):
            if not (path.parent/"trial.json").is_file():
                raise ValueError("orphan measurement "+str(path))
    for log in sorted((root/"logs").glob("**/trial.json")):
        t=read(log)
        if t["image"] not in versions or t.get("build") and t["build"] not in names.images:
            if strict:
                raise ValueError("unregistered measurement "+str(log))
            continue
        if t["mode"]!="measure":
            continue
        rec=inspect(log)
        arch,suite=rec.get("arch","x86_64"),rec.get("suite","standard")
        for name,v in rec["cases"].items():
            stats[arch,suite,name].append(v["user"])
        verified[log.parent.relative_to(root/"logs").as_posix()]=rec
    results=[]
    for folder,rec in verified.items():
        arch,suite=rec.get("arch","x86_64"),rec.get("suite","standard")
        cases=rec["cases"]
        ratios=[x["user"]/median(stats[arch,suite,n]) for n,x in cases.items()]
        excess=[2*(x["kernel"]+x["user"])-x["virtual_ns"] for x in cases.values()]
        results.append(dict(trial=folder,sha256=tag(rec),arch=arch,suite=suite,
                       images=" ".join(names.labels(rec)),intervals=len(cases),
                       control_user=cases["noop"]["user"],control_kernel=cases["noop"]["kernel"],
                       minimum_user_ratio=rfloat(min(ratios)),maximum_user_ratio=rfloat(max(ratios)),
                       maximum_virtual_excess_ns=max(excess)))
    for group in sorted((root/"rejected").glob("marker-intervals-*")):
        reasons=[]
        for h in (group/"SHA256SUMS").read_text().splitlines():
            expected,name=h.split("  ",1)
            if Path(name).is_absolute() or ".." in Path(name).parts or digest(group/name)!=expected:
                raise ValueError("changed excluded evidence")
        files=sorted(group.glob("*/trial.json"))
        for file in files:
            try:
                inspect(file)
            except ValueError as e:
                if not str(e).startswith(("marker interval","instruction volume","implausibly small")):
                    raise
                reasons.append([file.parent.name,str(e)])
        if not reasons or len(files)!=2:
            raise ValueError("unexplained exclusions")
        rejected.append(dict(folder=group.name,excluded=len(files),reasons=reasons))
    for group in sorted((root/"rejected").glob("formatter-g*-marker-*")):
        rejected.append(formatter_exclusion(root,group,verified,strict))
    n=sum(r["intervals"] for r in results)
    findings=dict(accepted=len(results),intervals=n,excluded=rejected,verified=tag(results),
                  minimum=min((r["minimum_user_ratio"] for r in results),default=None),
                  maximum=max((r["maximum_user_ratio"] for r in results),default=None))
    return results,findings


if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument("--strict",action="store_true")
    args=p.parse_args()
    print(review(strict=args.strict)[1])
