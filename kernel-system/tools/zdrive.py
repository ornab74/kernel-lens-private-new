#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Transfer predictions to complete, journaled applications on compressed RAM."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import gzip
import io
import os
from pathlib import Path
import shutil
from statistics import median
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
from modules import encode,sha
from run import validate
from surface import ROOT,read,save,tag,digest,rfloat
import zramdata as zd
import zramguest as raw
import zramstudy as study
from zpages_check import CONTROL,KEY,MODULE

INIT="guest/zdrive-init"
COMMAND="guest/zdrive-job.sh"
SQL="guest/zdrive-sql.py"
EMPTY="notes/zpages/empty.gz"
PROTOCOL="config/zdrive.json"
LOCK="models/zpages/mounted-predictions.json"
FINAL="models/zpages/mounted-after.json"
RESULT="results/zpages/mounted.json"
CSV="results/zpages/mounted.csv"
LOG=Path("logs/zpages/mounted")
SIZE=96*1024**2
PAIRS=7
FILES=[INIT,COMMAND,SQL,"tools/zdrive.py","guest/run.c","tools/run.py"]
JOBS={"za_disk":"Write full Ext4 image","zb_sparse":"Preserve zero blocks as holes",
      "zc_copy":"Restore SQLite catalog","zd_sql":"Delete three quarters of catalog",
      "ze_pack":"Commit and repack Git tree"}
SCORED=list(JOBS)[:-1]
ORDER=["noop",*JOBS]
GROUPS={"all":list(JOBS),"copies":list(JOBS)[:2],"database":list(JOBS)[2:4],
        "other":[n for n in JOBS if n!="za_disk"]}


def prepare(prefix,root=ROOT):
    uid="33333333-3333-4333-8333-333333333333"
    env=dict(os.environ,MKE2FS_CONFIG=str(prefix/"etc/mke2fs.conf"),
             LD_LIBRARY_PATH=str(prefix/"usr/lib/x86_64-linux-gnu"),E2FSPROGS_FAKE_TIME="1798070400")
    with TemporaryDirectory() as tmp:
        path=Path(tmp)/"drive.ext4"
        with path.open("xb") as f:
            f.truncate(SIZE)
        subprocess.run([prefix/"usr/sbin/mke2fs","-F","-q","-t","ext4","-m","0","-b","4096",
                        "-U",uid,"-E","lazy_itable_init=0,lazy_journal_init=0,hash_seed="+uid,path],
                       env=env,check=True)
        data=path.read_bytes()
    out=root/EMPTY
    if not out.exists():
        out.parent.mkdir(exist_ok=True,parents=True)
        with out.open("xb") as f:
            f.write(gzip.compress(data,compresslevel=4,mtime=0))
    if gzip.decompress(out.read_bytes())!=data:
        raise ValueError("different initial filesystem")


def effects(inputs):
    def chunks(name):
        data=inputs[name]
        if len(data)%zd.PAGE:
            raise ValueError("unaligned input")
        return [data[i:i+zd.PAGE] for i in range(0,len(data),zd.PAGE)]
    nonzero=b"".join(p for p in chunks("volume") if p!=bytes(zd.PAGE))
    selected=b"".join(b for a,b in zip(chunks("catalog"),chunks("pruned"),strict=True) if a!=b)
    return {k:zd.page_fields(payload) for k,payload in zip(SCORED,
            (inputs["volume"],nonzero,inputs["catalog"],selected),strict=True)}


def design(root,inputs):
    image=gzip.decompress((root/EMPTY).read_bytes())
    # Ext4 magic, block-size exponent, journal flag.
    if (len(image)!=SIZE or image[1080:1082]!=b"\x53\xef" or
            int.from_bytes(image[1048:1052],"little")!=2 or not image[1116]&4):
        raise ValueError("expected a 4 KiB journaled Ext4 volume")
    baseline=read(root/"logs/base/m01/trial.json")
    runtime=read(root/"config/runtime.json")
    if baseline["runtime"]!=runtime or digest(root/"config/manifest.json")!=runtime["manifest.json"]:
        raise ValueError("unrecognized standard runtime")
    return dict(schema=1,pairs=PAIRS,order=ORDER,groups=GROUPS,scored=SCORED,labels=JOBS,
                tree=baseline["checks"]["gitindex"],volume=sha(image),empty=digest(root/EMPTY),
                runtime=runtime,qemu=baseline["qemu_sha256"],firmware=baseline["firmware"],
                panel=digest(root/zd.MANIFEST),code={p:digest(root/p) for p in FILES},
                fields=effects(inputs),codec="lz4",block_bytes=zd.PAGE,
                control="A second fresh original guest shares the primary reference. Rotate the three launch positions across groups. Report absolute equal-code changes separately.",
                metric="Median percentage change in sums of kernel or combined guest instructions per pair.",
                forecast="Use both earlier direct-transfer fits and one original-only baseline. Score four new operations on reused payloads in percentage points. No payload model for Git.",
                limitations="File data estimates omit journal, filesystem metadata, writeback and Git object creation. Synthetic controls and the original-only run are excluded from comparisons.")


def suffix(root,key,mode,inputs,names):
    files={"drive":(0o40755,b"")}
    for name,p in (("init",INIT),("job.sh",COMMAND),("sql.py",SQL),("empty.gz",EMPTY)):
        files["drive/"+name]=0o100755 if name!="empty.gz" else 0o100644,(root/p).read_bytes()
    for name,data in (("mode",[mode]),("order",raw.PATHS),("reverse",reversed(raw.PATHS)),
                      ("symbols",sorted(names) if mode=="profile" else [])):
        files["drive/"+name]=0o100644,("\n".join(data)+"\n").encode()
    for k in ("catalog","volume"):
        files["drive/"+k]=0o100644,inputs[k]
    for name,rel in raw.PATHS.items():
        files["drive/"+name+".ko"]=0o100644,(root/"builds"/key/"modules"/rel).read_bytes()
    return encode(files)


def boot(image,rt,extra,folder,mode):
    qemu=Path(shutil.which("qemu-system-x86_64"))
    fw=Path(os.environ["QEMU_DATA"])
    with TemporaryDirectory() as tmp:
        init=Path(tmp)/"drive.cpio"
        with init.open("xb") as out,(rt/"guest.cpio").open("rb") as f:
            shutil.copyfileobj(f,out,length=2**20)
            out.write(extra)
        cmd=[qemu,"-nodefaults","-no-user-config","-display","none","-monitor","none",
             "-serial","stdio","-nic","none","-no-reboot","-machine","pc,accel=tcg","-cpu","max",
             "-smp","1","-m","1536M","-L",fw,"-bios",fw/"qboot.rom",
             "-rtc","base=2026-12-24T00:00:00,clock=vm","-kernel",image,"-initrd",init,
             "-append","console=ttyS0,115200 panic=1 kunit.enable=0 loglevel=4 rdinit=/drive/init",
             "-icount","shift=1,align=off,sleep=off"]
        if mode=="measure":
            cmd+=["-plugin",str((rt/"counter.so").resolve())+",log="+str((folder/"counters.csv").resolve())]
        with (folder/"serial.txt").open("xb") as f:
            subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT,timeout=5400,check=True)


def parse(folder,mode,plan,manifest,names):
    text=(folder/"serial.txt").read_text(errors="replace")
    rec=validate(text,ORDER,mode,folder)
    if mode not in ("profile","measure") or (folder/"counters.csv").exists()!=(mode=="measure"):
        raise ValueError("inconsistent drive counters")
    checks=rec["checks"]
    fields=plan["fields"]
    size=manifest["images"]["volume"]["bytes"]
    db=manifest["images"]["catalog"]["bytes"]
    if (checks["prepare"]!=plan["volume"] or checks["invariants"]!=f"4096 {size} {db}" or
            checks["ze_pack"]!=plan["tree"]):
        raise ValueError("filesystem, payload or Git tree differs")
    for k in SCORED:
        length,blocks=map(int,checks[k].split())
        expected=(fields[k]["pages"]*zd.PAGE if k=="zb_sparse" else (size if k=="za_disk" else db))
        if (length!=(size if k in SCORED[:2] else db) or
                blocks*512<expected or blocks*512>expected+zd.PAGE*16):
            raise ValueError("unexpected file allocation "+k+" "+checks[k])
    tokens=[v for v in text.splitlines() if v.startswith("ZD_")]
    def require(line):
        if not tokens or tokens.pop(0)!=line:
            raise ValueError("missing mounted evidence "+line)
    def numbers(prefix):
        if not tokens or not tokens[0].startswith(prefix+" "):
            raise ValueError("missing mounted field "+prefix)
        result=list(map(int,tokens.pop(0)[len(prefix)+1:].split()))
        if not result or min(result)<0:
            raise ValueError("invalid device statistics")
        return result
    def device(k):
        stat=numbers("ZD_ACCOUNT "+k)
        ram=numbers("ZD_RAM "+k)
        io_stats=numbers("ZD_IO "+k)
        if (len(stat)!=17 or len(ram)!=9 or len(io_stats)!=4 or any(io_stats[:3])
                or ram[0]>SIZE or ram[1]>ram[0] or ram[5]>ram[0]//zd.PAGE):
            raise ValueError("inconsistent compressed drive "+k)
        return dict(read_sectors=stat[2],written_sectors=stat[6],original=ram[0],compressed=ram[1],
                    uniform=ram[5],errors=io_stats[:3])
    require("ZD_BEGIN 6.12.123 "+mode+" 0")
    for n in raw.PATHS:
        require("ZD_LOAD "+n)
    state={"start":device("start")}
    hits={}
    for n in ORDER:
        require("ZD_JOB "+n)
        calls={}
        while tokens and tokens[0].startswith("ZD_HIT "):
            _,job,name,count=tokens.pop(0).split()
            if (mode!="profile" or n=="noop" or job!=n or name in calls or
                    name not in names or int(count)<=0):
                raise ValueError("inconsistent mounted trace")
            calls[name]=int(count)
        if mode=="profile" and n!="noop":
            if not any(names[s]["module"]==MODULE for s in calls):
                raise ValueError("no zram calls in "+n)
            hits[n]=calls
        last=state[next(reversed(state))]
        state[n]=device(n)
        sectors=state[n]["written_sectors"]-last["written_sectors"]
        if sectors<0 or (n!="noop" and sectors==0):
            raise ValueError("no drive writes for "+n)
        state[n]["delta_sectors"]=sectors
    if state["za_disk"]["delta_sectors"]<=state["zb_sparse"]["delta_sectors"]:
        raise ValueError("sparse copy did not avoid writes")
    require("ZD_SAME "+manifest["images"]["volume"]["sha256"])
    sql=manifest["pruned"]
    require(f'ZD_SQL {sql["rows"]} {sql["indexed_count"]} {sql["indexed_bytes"]}')
    require("ZD_TREE "+plan["tree"])
    state["remount"]=device("remount")
    for name in reversed(raw.PATHS):
        require("ZD_DROP "+name)
    if tokens or text.count("LENS COMPLETE")!=1:
        raise ValueError("unexpected drive records")
    return dict(**rec,accounting=state,trace=hits)


class Mounted:
    def __init__(self,root=ROOT,runtime=None):
        self.root=root
        self.runtime=runtime
        self.manifest=read(root/zd.MANIFEST)
        self.inputs=zd.load(root)
        self.plan=design(root,self.inputs)
        if runtime:
            save(root/PROTOCOL,self.plan)
            files=self.plan["runtime"]
            if (digest(Path(shutil.which("qemu-system-x86_64")))!=self.plan["qemu"] or
                    digest(Path(os.environ["QEMU_DATA"])/"qboot.rom")!=self.plan["firmware"] or
                    any(digest(runtime/name)!=files[name] for name in ("guest.cpio","counter.so"))):
                raise ValueError("different drive runtime")
        if self.plan!=read(root/PROTOCOL):
            raise ValueError("different drive plan")
        self.builds={k:raw.module_set(k,root) for k in study.BUILDS}
        a,b=[self.builds[k] for k in study.BUILDS]
        if a[0]!=b[0] or [n for n in raw.PATHS if a[1][n]!=b[1][n]]!=["zram"]:
            raise ValueError("unmatched mounted comparison")

    def visit(self,key,label,mode="measure"):
        image,modules,names=self.builds[key]
        path=self.root/LOG/label
        extra=suffix(self.root,key,mode,self.inputs,names)
        context=dict(schema=1,suite="zram-ext4",build=key,image=image,cpus=1,mode=mode,trial=label,
                     plan=tag(self.plan),modules=modules,extra=sha(extra),
                     functions=tag(names) if mode=="profile" else None)
        output=path/"trial.json"
        receipt=path/"inputs.json"
        if not output.exists():
            if not self.runtime or (path.exists() and any(path.iterdir())):
                raise ValueError("missing or interrupted mounted trial "+label)
            save(receipt,context)
            boot(self.root/"builds"/key/"bzImage",self.runtime,extra,path,mode)
        if read(receipt)!=context:
            raise ValueError("different drive context")
        parsed=parse(path,mode,self.plan,self.manifest,names)
        files=["inputs.json","serial.txt"]+(["counters.csv"] if mode=="measure" else [])
        trial=dict(**context,artifacts={p:digest(path/p) for p in files},**parsed)
        study.materialize(self.root,self.runtime,output.relative_to(self.root),trial)
        return trial

def forecast(reference,model,fields):
    if set(model["order"])&set(SCORED) or model["features"]!=study.FEATURES:
        raise ValueError("overlapping mounted labels or different features")
    rate=study.matrix(fields,SCORED)@np.asarray(model["coefficients"],dtype=float)
    return {n:rfloat(100*value*fields[n]["pages"]/reference["cases"][n]["kernel"])
            for n,value in zip(SCORED,rate,strict=True)}


def freeze(lab):
    root=lab.root
    first=read(root/study.LOCK)
    revised=read(root/study.LEARNED)
    if (revised["parent"]!=tag(first) or revised["evaluation"]!=tag(read(root/study.SCORE))
            or set(first["order"])!=set(zd.PROBES) or set(revised["order"])!=set(zd.JOBS)):
        raise ValueError("missing initial driver data")
    if not (root/LOCK).is_file() and (root/LOG).exists() and any(
            p.name!="original" for p in (root/LOG).iterdir()):
        raise ValueError("mounted observations before the prediction record")
    ref=lab.visit(CONTROL,"original")
    fields=lab.plan["fields"]
    frozen=dict(protocol=tag(lab.plan),initial=tag(first),prior=tag(revised),original=tag(ref),
                forecasts={"patterns":forecast(ref,first,fields),"updated":forecast(ref,revised,fields),
                           "zero":dict.fromkeys(SCORED,0.)},abstained=["ze_pack"])
    study.materialize(root,lab.runtime,LOCK,frozen)
    return frozen,ref


def paired(lab,number,workers,mode="measure"):
    labels=[*study.BUILDS,"repeat"] if mode=="measure" else list(study.BUILDS)
    order=labels.copy()
    if number%2==0:
        order.reverse()
    offset=(number-1)%len(order)
    order=order[offset:]+order[:offset]
    with ThreadPoolExecutor(workers) as pool:
        jobs={k:pool.submit(lab.visit,CONTROL if k=="repeat" else k,
                            f"{mode}-{number:02d}-{k}",mode) for k in order}
        group=[jobs[k].result() for k in labels]
    if any(t["checks"]!=group[0]["checks"] or t["image"]!=group[0]["image"] for t in group):
        raise ValueError("mismatched mounted group")
    return group


def describe(pairs,names):
    def amount(t,total):
        return sum(t["cases"][k]["kernel"]+(t["cases"][k]["user"] if total else 0) for k in names)
    if not names or set(names)-JOBS.keys() or len(set(names))!=len(names):
        raise ValueError("invalid mounted cohort")
    return {name:study.response([amount(a,total) for a,_ in pairs],[amount(b,total) for _,b in pairs])
            for name,total in (("kernel",False),("total",True))}


def score(pairs,repeats,lock,plan):
    if len(repeats)!=PAIRS or any(t["build"]!=CONTROL or t["checks"]!=a["checks"] or
            t["modules"]!=a["modules"] or t["trial"]==a["trial"] for t,(a,_) in zip(repeats,pairs,strict=True)):
        raise ValueError("different repeat control")
    controls=[(a,t) for t,(a,_) in zip(repeats,pairs,strict=True)]
    if len(pairs)!=PAIRS or not all(ref["checks"]==pairs[0][0]["checks"] for p in pairs for ref in p):
        raise ValueError("unequal mounted jobs")
    cases={}
    for k in ORDER:
        users=[t["cases"][k]["user"] for p in pairs for t in p]
        users.extend(t["cases"][k]["user"] for t in repeats)
        if min(users)<0.9*median(users) or max(users)>1.1*median(users):
            raise ValueError("user event variation in "+k)
        if k=="noop":
            continue
        counts=[[t["accounting"][k]["delta_sectors"] for t in p] for p in pairs]
        cases[k]=dict(title=JOBS[k],sectors=counts,control=describe(controls,[k]),**describe(pairs,[k]))
    forecasts=lock["forecasts"]
    error={name:rfloat(np.mean([abs(cases[k]["kernel"]["change_pp"]-pred[k]) for k in SCORED]))
           for name,pred in forecasts.items()}
    return dict(prediction=tag(lock),plan=tag(plan),mae_pp=error,pairs=PAIRS,
                trials=[[tag(t) for t in p] for p in pairs],cases=cases,
                repeats=[tag(t) for t in repeats],
                groups={k:dict(control=describe(controls,names),**describe(pairs,names)) for k,names in GROUPS.items()})


def update(lab,pairs,doc):
    prior=read(lab.root/study.LEARNED)
    fields={**lab.manifest["images"],**lab.plan["fields"]}
    seen=prior["order"]+SCORED
    y=prior["labels"]+[rfloat(median(a["cases"][k]["kernel"]-b["cases"][k]["kernel"]
                                      for a,b in pairs)/fields[k]["pages"]) for k in SCORED]
    coef,_,rank,_=np.linalg.lstsq(study.matrix(fields,seen),np.array(y),rcond=None)
    if rank!=3 or len(seen)!=len(set(seen)):
        raise ValueError("invalid refit")
    return dict(parent=tag(prior),evaluation=tag(doc),features=study.FEATURES,labels=y,order=seen,
                coefficients=list(map(rfloat,coef)),excluded=["ze_pack"])


def flat(lab,doc,lock):
    f=io.StringIO()
    out=csv.writer(f)
    out.writerow(["job","pair","baseline_kernel","edited_kernel","baseline_total","edited_total",
                  "baseline_sectors","edited_sectors","patterns_pct","refit_pct","kernel_delta_pct","total_delta_pct",
                  "repeat_kernel","repeat_total","same_kernel_pct","same_total_pct"])
    for k in JOBS:
        item=doc["cases"][k]
        a,b=item["kernel"],item["total"]
        pred=lock["forecasts"]
        for i in range(PAIRS):
            out.writerow([k,i+1,a["before"][i],a["after"][i],b["before"][i],b["after"][i],
                          *item["sectors"][i],*(-pred[n][k] if k in SCORED else "" for n in ("patterns","updated")),
                          -a["runs"][i],-b["runs"][i],item["control"]["kernel"]["after"][i],
                          item["control"]["total"]["after"][i],-item["control"]["kernel"]["runs"][i],
                          -item["control"]["total"]["runs"][i]])
    path=lab.root/CSV
    if lab.runtime and not path.exists():
        path.write_bytes(f.getvalue().encode())
    if path.read_bytes()!=f.getvalue().encode():
        raise ValueError("different mounted pairs")


def study_all(lab,workers=2):
    lock,reference=freeze(lab)
    if lab.runtime:
        print("Mounted forecast frozen",tag(lock),flush=True)
    pairs=[]
    repeats=[]
    for number in range(1,PAIRS+1):
        a,b,repeat=paired(lab,number,workers)
        if a["checks"]!=reference["checks"]:
            raise ValueError("inconsistent mounted reference")
        pairs.append([a,b])
        repeats.append(repeat)
        if lab.runtime:
            print("Checked complete application group",number,flush=True)
    doc=score(pairs,repeats,lock,lab.plan)
    flat(lab,doc,lock)
    traces={}
    for t in paired(lab,1,workers,"profile"):
        if t["checks"]!=reference["checks"]:
            raise ValueError("different application trace")
        key=t["build"]
        names=lab.builds[key][2]
        functions={}
        for k,values in t["trace"].items():
            for n,v in values.items():
                functions.setdefault(n,dict(**names[n],hits={}))["hits"][k]=v
        traces[key]=dict(trial=tag(t),functions=functions)
    doc["traces"]=traces
    study.materialize(lab.root,lab.runtime,RESULT,doc)
    study.materialize(lab.root,lab.runtime,FINAL,update(lab,pairs,doc))
    return doc


def registered(root):
    return dict(observed=tag(study_all(Mounted(root))),prediction=tag(read(root/LOCK)),
                updated=tag(read(root/FINAL)),plan=tag(read(root/PROTOCOL)))


def panel(root,receipt):
    values={name:read(root/p) for name,p in (("observed",RESULT),("prediction",LOCK),
                                           ("updated",FINAL),("plan",PROTOCOL))}
    if ({n:tag(v) for n,v in values.items()}!=receipt or
            values["updated"]["evaluation"]!=receipt["observed"] or
            values["observed"]["prediction"]!=receipt["prediction"] or
            values["prediction"]["protocol"]!=receipt["plan"]):
        raise ValueError("unexpected mounted result")
    return values


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--runtime",type=Path,help="record the mounted panel in new lab output")
    p.add_argument("--prefix",type=Path,help="use the lab e2fsprogs to create the initial Ext4 filesystem")
    p.add_argument("-j",type=int,choices=(1,2,3),default=2)
    args=p.parse_args()
    if args.prefix:
        prepare(args.prefix.resolve())
    result=study_all(Mounted(ROOT,args.runtime),args.j)
    print("Mounted guest instruction savings",result["groups"]["all"]["kernel"]["change_pp"],
          "percentage points. Absolute errors",result["mae_pp"])
