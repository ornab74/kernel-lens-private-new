"""Cross-kernel checks for interactive programs and for additional example-based repairs."""
from argparse import ArgumentParser
import gzip
import json
from pathlib import Path
from struct import pack
import subprocess
import sys
from tempfile import TemporaryDirectory

from dialect.evidence import APPS as COUNTED,REBUILD as COUNTED_INDEX
from live.examples import visible as live_examples
from live.fixtures import contracts as live_data
from live.score import output as live_folder
from repair.evaluate import REBUILD,DEST,data as search_data
from shared import ROOT,check,encode,filehash,read_program,record,save,sha
from .guest import BASE,FLAGS,HERE,KERNELS,LOCATIONS,SPECIAL,OPTIONS,boot,cpio,prepare,verify_console

LIVE = ROOT/"live"
TARGETS = ("interactive","repairs")


def session(rows):
    result = bytearray(pack("<I",len(rows)))
    for x,y in rows:
        check(1<=len(x)<=4096 and 1<=len(y)<=4096,"turn size")
        result.extend(pack("<II",len(x),len(y))+x+y)
    return bytes(result)


def cases(target,name,group,large):
    if target=="interactive":
        label = "workload" if large else "random-15"
        tests = live_examples(name)+[next(v for k,v in live_data(name) if k==label)]
        return [[(session(v),b"") for v in tests],sum(len(y) for v in tests for _,y in v),sum(map(len,tests))]
    stream = list(search_data(group,name))
    chosen = stream[:2]+[stream[-1] if large else stream[-2]]
    last = "workload" if large else ("random-23" if group=="study" else "generated-23")
    check([t for t,_,_ in chosen]==["visible-0","visible-1",last] and
          all(y[0]==0 for _,_,y in chosen),"repair fixture")
    values = [(x,y[1]) for _,x,y in chosen]
    return [values,sum(len(y) for _,y in values),0]


def jobs(target,smoke):
    if target=="interactive":
        for group in (("assistant",) if smoke else ("assistant","local")):
            path = LIVE/(group+"-portable.json")
            for name,entry in json.loads(path.read_bytes())["applications"].items():
                answer = read_program(live_folder(group,name)/"app")
                plan = (LIVE/"plans"/group/(name+".liv")).read_bytes()
                check(sha(answer)==entry["file"] and sha(plan)==entry["plan"],"changed interactive program")
                yield group+"-"+name,name,"live",plan,answer
    else:
        catalogs = (("search",REBUILD,DEST),("dialect",COUNTED_INDEX,COUNTED))
        for prefix,registry,parent in catalogs:
            for key,entry in json.loads(registry.read_bytes())["applications"].items():
                raw = read_program(parent/key/"app")
                plan = (parent/key/"plan.act").read_bytes()
                check(sha(raw)==entry["image"] and sha(plan)==entry["plan"],"changed additional program")
                yield prefix+"-"+key,entry["target"],entry["panel"],plan,raw


def inventory(target,large,smoke=False):
    files,seen,rows,raws = {},{},[],[]
    for key,name,group,plan,raw in jobs(target,smoke):
        if (group,name) not in seen:
            ix = len(seen)
            part,size,turns = cases(target,name,group,large)
            for j,(x,y) in enumerate(part):
                if target=="interactive":
                    files[f"turns{ix}_{j}"] = x
                else:
                    files[f"i{ix}_{j}"] = x
                    files[f"o{ix}_{j}"] = y
            seen[group,name] = ix,size,turns
        ix,size,turns = seen[group,name]
        files["p"+str(len(rows))] = plan
        rows.append(dict(name=key,digest=sha(raw),plan=sha(plan),data=ix,bytes=size,exchanges=turns))
        raws.append(raw)
    check(rows,"no programs for validation")
    files["inventory"] = (f"{len(rows)} 3\n"+"".join(
        f"{r['name']} {r['digest']} {r['data']}\n" for r in rows)).encode()
    return files,raws,dict(jobs=rows,cases=3,exchanges=sum(r["exchanges"] for r in rows),
                           excluded=len(raws),unique_elves=len(set(raws)))


def tools(target,folder):
    if target=="repairs":
        return prepare(folder)
    supervisor,writer = folder/"init",folder/"emit"
    subprocess.run(["gcc",*FLAGS,HERE/"interactive.c","-o",supervisor,"-lcrypto"],check=True)
    subprocess.run([sys.executable,"-B","-m","live.distribute","static","--output",writer],cwd=ROOT,check=True)
    return {"init":supervisor.read_bytes(),"emit":writer.read_bytes()}


def settings(target):
    used = ["portable/"+name for name in ("extended.py","interactive.c","init.c","guest.py","emit.c",
                                           "export.py","images.json")]
    if target=="interactive":
        used.extend(["live/"+name for name in ("assistant-portable.json","local-portable.json","distribute.py",
                                               "build.json","emit.c","cases.json")])
    else:
        used.extend(["repair/rebuild.json","repair/native.json","dialect/rebuild.json","dialect/native.json",
                     "portable/build.json"])
    return dict(target=target,source={k:filehash(ROOT/k) for k in used},options=OPTIONS,flags=FLAGS)


def run(target,images,folder,timeout,smoke):
    if not smoke:
        folder.mkdir(mode=0o700)
    info = dict(settings=settings(target)) if not smoke else {}
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        executables = tools(target,work)
        for long in (False,True):
            versions = ([SPECIAL] if long else [v for v in KERNELS if v!=SPECIAL]) if not smoke else [SPECIAL]
            files,raws,meta = inventory(target,long,smoke)
            data,parts = cpio({**executables,**files})
            check(all(raw not in data for raw in raws),"image present before inference")
            path = work/("all.cpio" if long else "small.cpio")
            save(path,data)
            meta.update(archive=sha(data),files=parts,bytes=len(data))
            info["all" if long else "small"] = meta
            for version in versions:
                kernel = BASE if smoke else (images/version).resolve()
                check(filehash(kernel)==(LOCATIONS["base"] if smoke else KERNELS[version]),"wrong test kernel")
                console,verdict = boot(work,kernel,path,version,meta,timeout)
                if not smoke:
                    record(folder/(version+".log.gz"),gzip.compress(console,mtime=0),True)
                    info[version] = verdict
                print(target,version,meta["exchanges"],"interactive exchanges",flush=True)
            if smoke:
                return
    record(folder/"observations.json",encode(info),True)
    verify(target,folder)


def verify(target,folder):
    data = json.loads((folder/"observations.json").read_bytes())
    check(data["settings"]==settings(target),"guest configuration changed")
    for key in ("small","all"):
        files,_,meta = inventory(target,key=="all")
        plan = data[key]
        check(all(meta[k]==plan[k] for k in meta),"job mismatch")
        check(set(plan["files"])==set(files)|{"dev","dev/console","dev/null","init","emit","TRAILER!!!"},
              "unexpected file")
        check({k for k,v in plan["files"].items() if v["mode"]=="0o100755"}=={"init","emit"},"guest binaries")
        for name,blob in files.items():
            check(plan["files"][name]==dict(mode="0o100444",sha256=sha(blob),size=len(blob)),"wrong data")
    for version,digest in KERNELS.items():
        plan = data["all" if version==SPECIAL else "small"]
        console = gzip.decompress((folder/(version+".log.gz")).read_bytes())
        verdict = verify_console(console,version,plan)
        check(data[version]["image"]==digest and all(data[version][k]==v for k,v in verdict.items()),"guest record")
    print(target,len(KERNELS),"kernels",sum(data[v]["tests"] for v in KERNELS),"sessions",
          data["all"]["exchanges"]+(len(KERNELS)-1)*data["small"]["exchanges"],"interactive exchanges")


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("target",choices=TARGETS)
    cli.add_argument("action",choices=("smoke","run","verify"))
    cli.add_argument("--images",type=Path)
    cli.add_argument("--timeout",type=int,default=1800)
    cli.add_argument("--output",type=Path)
    args = cli.parse_args()
    folder = (args.output or HERE/("boots-"+args.target)).resolve()
    check(args.action!="run" or args.images,"specify the six images")
    if args.action=="verify":
        verify(args.target,folder)
    else:
        run(args.target,args.images,folder,args.timeout,args.action=="smoke")
