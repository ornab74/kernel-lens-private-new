#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run the two selected counter changes through the ordinary x86 kernel pipeline."""
import argparse
from pathlib import Path
import shutil
from concurrent.futures import ThreadPoolExecutor

from build import variant
from deps import verify as check_graph
from experiment import prepare
from fields import fields
from formatter_transfer import POLICY, execute, policy, put
from learn import check_audit, identity, ledger, record, units
from provenance import check
from run import boot
from screen import screen
from surface import ROOT, digest, read, save

KEYS=("pairwrite","reportpair")


def immutable(src,dst):
    dst.parent.mkdir(exist_ok=True,parents=True)
    if not dst.exists():
        with src.open("rb") as incoming,dst.open("xb") as out:
            shutil.copyfileobj(incoming,out,length=2**20)
    if src.is_symlink() or dst.is_symlink() or digest(src)!=digest(dst):
        raise ValueError("different build evidence "+str(dst))


def import_replay(key,work,images,root=ROOT):
    # This optional path allows a second kernel configuration to use the
    # primary source tree while the counter changes are measured elsewhere.
    from formatter_replay import KEYS as order, validate_step, check_registered
    for name in order[:3]:
        control=validate_step(root,work,name)
        check_registered(root,control)
    evidence=validate_step(root,work,key)
    work=work.resolve()
    meta=read(work/"builds"/key/"build.json")
    if (meta["config"]!=digest(root/"config/linux.config") or
            meta["modules"]!=read(root/"builds/base/build.json")["modules"]):
        raise ValueError("changed build configuration or modules")
    graph,_=check_graph(work,key)
    for filename in (graph["graph"]+".json.gz",key+".json","spellings/"+key+".json"):
        src=work/"dependencies"/filename
        dst=root/"dependencies"/filename
        if filename.endswith(".gz") and dst.exists():
            from surface import load_gz
            if load_gz(src)!=load_gz(dst):
                raise ValueError("different compiler graph")
        else:
            immutable(src,dst)
    target=work/"builds"/key
    for p in sorted(target.rglob("*")):
        if p.is_file() and p.name!="build.json":
            immutable(p,root/p.relative_to(work))
    immutable(work/"images"/key,images/key)
    immutable(target/"build.json",root/"builds"/key/"build.json")
    check_registered(root,evidence)


def build(key,src,objects,images,jobs,replay=None,root=ROOT):
    spec=read(root/"config"/(key+".json"))
    request=dict(spec=spec,patch=digest(root/"patches"/(key+".patch")))
    save(root/"models"/key/"request.json",request)
    if replay:
        import_replay(key,replay,images,root)
    elif not (root/"builds"/key/"build.json").exists():
        if src is None or objects is None:
            raise ValueError("supply the kernel tree and object directory")
        check(src,root/"config/release.json.gz",[])
        variant(src,objects,key,images,jobs=jobs)
    meta=identity(root,key)
    if (digest(images/key)!=meta["elf"] or
            digest(root/"notes/counter-samples/pairwrite.c")!=meta["delta"]["fs/seq_file.c"]):
        raise ValueError("different debug image or helper")
    check_graph(root,key)
    prepare(key,spec,root)


def repeat(key,src,objects,jobs):
    from rebuild_check import repeat as again
    again(src,objects,key,jobs)
    # A build from the relocated kit has a separate physical transcript.
    # The log used to reproduce DWARF prefixes comes from this direct rebuild.
    target=ROOT/"logs"/(key+"-build.log")
    if not target.is_file():
        immutable(ROOT/"analysis/rebuilds"/(key+".log"),target)


def run(key,actions,opt):
    if opt.workers<1 or opt.jobs<1:
        raise ValueError("require positive parallelism")
    put(ROOT,POLICY,policy(ROOT))
    subject=ROOT/"builds"/key
    log=ROOT/"logs"/key
    def test(path,mode,runtime,cpus=1):
        if not (path/"trial.json").is_file():
            if runtime is None:
                raise ValueError("missing guest runtime for "+mode)
            boot(subject/"bzImage",runtime,path,mode,timeout=7200,cpus=cpus)
    for phase in actions:
        print("BEGIN",key,phase,flush=True)
        if phase=="build":
            build(key,opt.source,opt.objects,opt.images,opt.jobs,opt.replay)
        elif phase=="repeat":
            repeat(key,opt.source,opt.objects,opt.jobs)
        elif phase=="kunit":
            test(log/"kunit","kunit",opt.runtime)
            units(ROOT,key)
        elif phase=="probe":
            if key!="reportpair":
                raise ValueError("probe comes after the independent edit")
            execute("probe",opt.runtime)
        elif phase=="screen":
            if key=="reportpair":
                from formatter_transfer import LOCK
                if not (ROOT/LOCK).is_file():
                    raise ValueError("freeze the independent projection first")
            screen(key,opt.runtime,opt.workers,3)
        elif phase=="profile":
            with ThreadPoolExecutor(min(opt.workers,2)) as pool:
                a=pool.submit(test,log/"profile","profile",opt.runtime)
                b=pool.submit(test,ROOT/"logs/validation"/key,"audit",opt.audit,2)
                a.result()
                b.result()
            check_audit(ROOT,key,full=True)
            fields(subject,log/"profile",ROOT/"results"/key)
        elif phase=="learn":
            if key=="reportpair" and not any(e["build"]=="pairwrite" for e in ledger(ROOT)):
                raise ValueError("register the independent edit first")
            record(key)
        print("DONE",key,phase,flush=True)


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("build",choices=KEYS)
    ap.add_argument("actions",nargs="+",choices=("build","kunit","probe","screen","profile","learn","repeat"))
    for name in ("source","objects","runtime","audit","replay"):
        ap.add_argument("--"+name,type=Path)
    ap.add_argument("--images",type=Path,default=Path("images"))
    ap.add_argument("-j","--jobs",type=int,default=4)
    ap.add_argument("--workers",type=int,default=2)
    opt=ap.parse_args()
    run(opt.build,opt.actions,opt)
