#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Build and verify the fourth cell of a kernel by zram experiment."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from surface import ROOT, read, save, load_gz, tag, digest
from provenance import check,reference_build
from learn import identity
from deps import check_objects
from index import index
from refresh import patched
from zpages_check import MODULE,SOURCE
import components_map

BASE="broadbase"
KERNEL="broadopt"
DRIVER="zpages"
JOINT="joint"
SYSTEMS=(BASE,KERNEL,DRIVER,JOINT)
RECEIPT="results/joint/composition.json"
TRACE="logs/joint-build.log"


def spec(actions):
    x=actions[KERNEL]
    y=actions[DRIVER]
    if y["files"]!=[SOURCE] or y["module"]!=MODULE or SOURCE in x["files"]:
        raise ValueError("expected separate built-in and driver changes")
    return dict(title="Optimized kernel with grouped zram page checks",group="Combined system",
                files=sorted([*x["files"],SOURCE]),module=MODULE,parents=[KERNEL,DRIVER],
                description="Run the two previously separate changes together on one journaled filesystem.",
                contract="Keep the optimized boot image, compiler policy and all other modules identical. Check all four combinations on the same application work.")


def patch(root):
    first=(root/"patches/broadopt.patch").read_bytes()
    driver=(root/"patches/zpages.patch").read_bytes()
    return first.rstrip(b"\n")+b"\n"+driver[driver.index(b"--- a/"):]


def configure(root=ROOT):
    path=root/"config/actions.json"
    actions=read(path)
    action=spec(actions)
    if JOINT not in actions:
        actions[JOINT]=action
        path.write_text(json.dumps(actions,indent=2)+"\n")
    if read(path)[JOINT]!=action or reference_build(JOINT)!=BASE:
        raise ValueError("wrong joint configuration")
    target=root/"patches/joint.patch"
    if not target.exists():
        target.write_bytes(patch(root))
    if target.read_bytes()!=patch(root):
        raise ValueError("source composition changed")


def verify_cells(meta):
    """Treat boot identity and driver identity as two independent factors."""
    if set(meta)!=set(SYSTEMS):
        raise ValueError("need all four systems")
    b,k,d,j=(meta[c] for c in SYSTEMS)
    fixed=("config","release_sha","objects","compiler")
    primary=("image","elf","build_id","text","image_bytes","text_bytes")
    for field in fixed:
        if len({row[field] for row in meta.values()})!=1:
            raise ValueError("different kernel setup "+field)
    for field in primary:
        if b[field]!=d[field] or k[field]!=j[field]:
            raise ValueError("driver edit changed the kernel "+field)
    if b["image"]==k["image"] or b["text"]==k["text"]:
        raise ValueError("missing kernel change")
    if b["modules"]!=k["modules"] or d["modules"]!=j["modules"]:
        raise ValueError("different modules across kernels")
    if (set(b["modules"])!=set(d["modules"]) or
            {p for p in b["modules"] if b["modules"][p]!=d["modules"][p]}!={MODULE} or
            b["modules"][MODULE]["sha256"]==d["modules"][MODULE]["sha256"]):
        raise ValueError("wrong driver substitution")
    if (b["changed"] or d["changed"]!=[SOURCE] or SOURCE in k["changed"] or
            j["changed"]!=sorted([*k["changed"],SOURCE]) or j["delta"]!={**k["delta"],SOURCE:d["delta"][SOURCE]}):
        raise ValueError("different merged source")
    return {c:dict(image=m["image"],elf=m["elf"],driver=m["modules"][MODULE]["sha256"],
                   modules=tag(m["modules"]),index=m["index_hash"],data=tag(m)) for c,m in meta.items()}


def verify_index(merged,kernel,driver):
    if not merged["compiled"]==kernel["compiled"]==driver["compiled"]:
        raise ValueError("different object inputs")
    if merged["sources"]!={**kernel["sources"],SOURCE:driver["sources"][SOURCE]}:
        raise ValueError("joined source versions disagree")
    for label,other,match in (("kernel",kernel,False),("modules",driver,True)):
        want=[r for r in other["symbols"] if bool(r[5])==match]
        got=[r for r in merged["symbols"] if bool(r[5])==match]
        if not got or got!=want:
            raise ValueError("joined index differs in "+label)
    return dict(kernel=sum(not r[5] for r in merged["symbols"]),modules=sum(bool(r[5]) for r in merged["symbols"]))


def composition(root=ROOT):
    actions=read(root/"config/actions.json")
    target=root/"patches/joint.patch"
    if actions[JOINT]!=spec(actions) or target.read_bytes()!=patch(root):
        raise ValueError("different combined action")
    meta={c:read(root/"builds"/c/"build.json") for c in SYSTEMS}
    cells=verify_cells(meta)
    if meta[JOINT]["changed"]!=actions[JOINT]["files"]:
        raise ValueError("different registered files")
    tables={}
    components={}
    for name in (JOINT,KERNEL,DRIVER):
        table=load_gz(root/"builds"/name/"index.json.gz")
        tables[name]=table
        doc,_=components_map.verify(root,name,table)
        components[name]=dict(lists=doc["lists"],graph=doc["graph"],parts=tag(doc["parts"]))
    # Feedback targets change compiler invocations. The constituent lists must
    # still agree. The module-only step preserves the optimized input graph.
    if (components[JOINT]!=components[KERNEL] or
        components[JOINT]["lists"]!=components[DRIVER]["lists"]):
        raise ValueError("inconsistent joint Kbuild inputs")
    indexes=verify_index(tables[JOINT],tables[KERNEL],tables[DRIVER])
    driver=read(root/"analysis/linked/zpages.json")
    return dict(systems=cells,components=components,symbols=indexes,source=digest(target),
                inherited=tag(driver),modules=len(meta[JOINT]["modules"]),log=digest(root/TRACE),
                policy=tag(read(root/"models/broadopt/wide-plan.json")))


def build(src,work,jobs):
    """Use the verified optimized Kbuild directory, keeping the exact compiler settings."""
    import broad_coverage as coverage
    import wideopt
    configure()
    if jobs<1:
        raise ValueError("positive job count")
    obj=work/"broad-objects"
    dest=ROOT/"builds"/JOINT
    image=work/"images"/JOINT
    log=ROOT/TRACE
    if dest.exists() or image.exists() or log.exists():
        raise FileExistsError(JOINT)
    original=identity(ROOT,KERNEL)
    driver=identity(ROOT,DRIVER)
    check_objects(obj,original)
    check(src,ROOT/"config/release.json.gz",[])
    spec=wideopt.plan()
    if spec!=read(ROOT/wideopt.LOCK):
        raise ValueError("wrong fitted compiler policy")
    folder=work/"joint-compiler"
    folder.mkdir()
    env=dict(os.environ,KBUILD_BUILD_TIMESTAMP="2026-12-24 00:00:00 UTC",
             KBUILD_BUILD_USER="lab",KBUILD_BUILD_HOST="offline",KBUILD_BUILD_VERSION="1",
             LENS_OBJECTS=str(obj),LENS_REPORT=str(folder/"feedback"),LENS_INPUT=str(ROOT/coverage.INPUT),
             LENS_UNITS=" ".join(spec["targets"]),LENS_COMPILER=str(ROOT/"tools/feedback-cc"),
             LENS_GCC=str(ROOT/"tools/locality-cc"),LENS_LOCALITY=str(ROOT/wideopt.RECIPE),
             LENS_LOCAL_LOG=str(folder/"inline"))
    with tempfile.TemporaryDirectory() as tmp,patched(src,JOINT) as files:
        inputs=coverage.profiles(Path(tmp))
        if inputs!=read(ROOT/coverage.INPUT):
            raise ValueError("different training inputs")
        with wideopt.placed(obj,spec,inputs,Path(tmp)/"profiles"),log.open("xb") as f:
            subprocess.run(["make","-C",src,"O="+str(obj),"ARCH=x86_64","KCFLAGS=-g1",
                            "-j"+str(jobs),wideopt.COMPILER,"bzImage","modules"],
                           stdout=f,stderr=subprocess.STDOUT,check=True,env=env)
        check_objects(obj,dict(original,modules=driver["modules"]))
        print("Combined build verified against the optimized kernel and all",len(driver["modules"]),"modules",flush=True)
        meta=index(src,obj,dest,files,ROOT/coverage.SOURCE,ROOT/"config/release.json.gz")
        shutil.copyfile(obj/"vmlinux",image)
        if digest(image)!=meta["elf"]:
            raise ValueError("different debug ELF")
        components_map.capture(JOINT,obj)
    check(src,ROOT/"config/release.json.gz",[])
    proof=composition()
    save(ROOT/RECEIPT,proof)
    print("Joint binary and source receipts",tag(proof),proof["symbols"],flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("source",type=Path)
    p.add_argument("work",type=Path)
    p.add_argument("-j",type=int,default=4)
    args=p.parse_args()
    build(args.source.resolve(),args.work.resolve(),args.j)
