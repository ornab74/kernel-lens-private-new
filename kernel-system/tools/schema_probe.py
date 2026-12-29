#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Check every proc schema difference between configurations in separate boots."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import os
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory

from modules import encode
from storage import run
from surface import ROOT,read,save,digest,tag,compare_runtime,load_gz
from deps import settings

INIT="guest/schema-init"
LOG=Path("logs/contracts")
RESULT=Path("analysis/contracts")
PATHS=["net/snmp","net/netstat","net/dev","meminfo","vmstat"]
REFERENCE="base"
WIDE="broadbase"
KEYS=(REFERENCE,WIDE,"broadstack","broadopt")


def fingerprint(rows):
    if set(rows)!=set(PATHS) or any(not rows[k] for k in PATHS):
        raise ValueError("incomplete schema")
    return sha256("\n".join(line for k in PATHS for line in rows[k]).encode()).hexdigest()


def parse(text):
    if any(bad in text for bad in ("SCHEMA_ERROR","Kernel panic","Oops:","Call Trace:","BUG:","WARNING:")):
        raise ValueError("startup diagnostics in schema guest")
    lines=[line for line in text.splitlines() if line.startswith(("SCHEMA_","CHECK "))]
    if not lines or lines.pop(0)!="SCHEMA_START 6.12.123 0":
        raise ValueError("missing one-CPU schema run")
    check=lines.pop(0)
    fields={}
    for path in PATHS:
        if not lines or lines.pop(0)!="SCHEMA_FILE "+path:
            raise ValueError("ambiguous field sequence")
        fields[path]=[]
        while lines and lines[0].startswith("SCHEMA_FIELD "):
            fields[path].append(lines.pop(0).split(" ",1)[1])
    value=fingerprint(fields)
    if lines!=["SCHEMA_COMPLETE"] or check!="CHECK invariants "+value:
        raise ValueError("ordered fields differ from original invariant")
    return dict(invariants=value,fields=fields)


def probe(key,runtime=None,root=ROOT):
    if key not in KEYS:
        raise ValueError(key)
    meta=read(root/"builds"/key/"build.json")
    binary=root/"builds"/key/"bzImage"
    log=root/LOG/key
    path=log/"serial.txt"
    standard=read(root/"logs/base/m01/trial.json")
    files=read(root/"config/runtime.json")
    overlay=encode({"storage-init":(0o100755,(root/INIT).read_bytes())})
    if standard["runtime"]!=files or digest(binary)!=meta["image"]:
        raise ValueError("unknown kernel or VM")
    info=dict(build=key,image=meta["image"],config=meta["config"],runtime=files,
              init=digest(root/INIT),extra=sha256(overlay).hexdigest(),
              firmware=standard["firmware"],qemu=standard["qemu_sha256"])
    if runtime:
        qemu=Path(shutil.which("qemu-system-x86_64"))
        fw=Path(os.environ["QEMU_DATA"])
        if (digest(qemu)!=info["qemu"] or digest(fw/"qboot.rom")!=info["firmware"] or
                any(digest(runtime/k)!=files[k] for k in ("guest.cpio","ext4.raw"))):
            raise ValueError("different guest runtime")
        save(log/"inputs.json",info)
        if not path.exists():
            with TemporaryDirectory() as tmp:
                init=Path(tmp)/"schema.cpio"
                with init.open("xb") as out,(runtime/"guest.cpio").open("rb") as f:
                    shutil.copyfileobj(f,out,length=2**20)
                    out.write(overlay)
                run(binary,init,runtime/"ext4.raw",path,qemu,fw,1800)
    if read(log/"inputs.json")!=info:
        raise ValueError("different proc schema setup")
    doc=dict(build=key,image=meta["image"],inputs=tag(info),serial=digest(path),**parse(path.read_text()))
    receipt=root/RESULT/(key+".json")
    if runtime:
        save(receipt,doc)
    if read(receipt)!=doc:
        raise ValueError("different schema capture")
    return doc


SOURCE=Path("notes/contracts")
LINUX=("fs/proc/meminfo.c","mm/vmstat.c","net/mptcp/mib.c","net/mptcp/Makefile")
CONFIGS={"CONFIG_MPTCP":"y","CONFIG_CMA":"y","CONFIG_ZSMALLOC":"m",
         "CONFIG_MEMORY_BALLOON":"y","CONFIG_BALLOON_COMPACTION":"y"}


def sources(root,src=None):
    release=load_gz(root/"config/release.json.gz")["files"]
    output={}
    for filename in LINUX:
        target=root/SOURCE/filename
        if src and not target.exists():
            if digest(src/filename)!=release[filename][1]:
                raise ValueError("different schema source "+filename)
            target.parent.mkdir(exist_ok=True,parents=True)
            shutil.copyfile(src/filename,target)
        if digest(target)!=release[filename][1]:
            raise ValueError("source outside release")
        output[filename]=target.read_text()
    return output


def project(base,files):
    # These are additions from enabled Linux options, in the order emitted
    # by this release. No field from the reference is deleted or rearranged.
    net=files["net/mptcp/mib.c"]
    if "obj-$(CONFIG_MPTCP) += mptcp.o" not in files["net/mptcp/Makefile"]:
        raise ValueError("missing MPTCP selection")
    names=re.findall(r'^\s*SNMP_MIB_ITEM\("([^"]+)"',net,re.M)
    if len(names)!=75 or len(set(names))!=75:
        raise ValueError("different MPTCP table")
    rows={k:list(v) for k,v in base.items()}
    additions=[]
    header="MPTcpExt: "+" ".join(names)
    if not rows["net/netstat"][-1].startswith("IpExt: "):
        raise ValueError("unexpected IPv4 headers")
    rows["net/netstat"].append(header)
    additions.append(dict(path="net/netstat",config="CONFIG_MPTCP",keys=[header],
                          file="net/mptcp/mib.c",line=114,columns=len(names)))
    rules=[
        ("meminfo","Percpu","HugePages_Total","CONFIG_CMA",["CmaTotal","CmaFree"],156),
        ("vmstat","nr_bounce","nr_free_cma","CONFIG_ZSMALLOC",["nr_zspages"],1204),
        ("vmstat","htlb_buddy_alloc_fail","unevictable_pgs_culled","CONFIG_CMA",
         ["cma_alloc_success","cma_alloc_fail"],1366),
        ("vmstat","unevictable_pgs_stranded","swap_ra","CONFIG_MEMORY_BALLOON",
         ["balloon_inflate","balloon_deflate"],1404),
        ("vmstat","balloon_deflate","swap_ra","CONFIG_BALLOON_COMPACTION",["balloon_migrate"],1407)]
    for path,left,right,flag,keys,line in rules:
        file="fs/proc/meminfo.c" if path=="meminfo" else "mm/vmstat.c"
        code=files[file].splitlines()
        if flag not in code[line-2] or any('"'+s not in code[line+i-1] for i,s in enumerate(keys)):
            raise ValueError("different source guard "+flag)
        row=rows[path]
        at=row.index(left)+1
        if row[at]!=right or any(s in row for s in keys):
            raise ValueError("unexpected insertion point")
        row[at:at]=keys
        additions.append(dict(path=path,config=flag,keys=keys,file=file,line=line,columns=len(keys)))
    return rows,additions


def evidence(root=ROOT,src=None):
    a,b=[probe(key,root=root) for key in KEYS[:2]]
    c,d=[settings(root/"config"/(k+".config")) for k in ("linux","broad")]
    if any(c.get(k,"n")!="n" or d.get(k)!=v for k,v in CONFIGS.items()):
        raise ValueError("different proc field configuration")
    # Each independent probe must reproduce the digest from the original
    # unmodified guest. Only an additive, source-backed projection is valid.
    for probe_doc in (a,b):
        k=probe_doc["build"]
        before=read(root/"logs"/k/"m01/trial.json")
        if before["image"]!=probe_doc["image"] or before["checks"]["invariants"]!=probe_doc["invariants"]:
            raise ValueError("different main panel signature")
    expected,rules=project(a["fields"],sources(root,src))
    if (expected!=b["fields"] or fingerprint(expected)!=b["invariants"] or
            sum(len(v) for v in a["fields"].values())!=203):
        raise ValueError("unexplained proc entry, removal or reordering")
    result=dict(before=tag(a),after=tag(b),original=a["invariants"],wide=b["invariants"],
                reference=a["image"],other=b["image"],config=CONFIGS,additions=rules,
                original_rows=sum(map(len,a["fields"].values())),wide_rows=sum(map(len,b["fields"].values())))
    file=root/RESULT/"comparison.json"
    if src:
        save(file,result)
    if read(file)!=result:
        raise ValueError("different configuration evidence")
    return result


def cross_check(old,new,root=ROOT):
    # Only these two reference families may use this comparison. A changed
    # build is required to pass the ordinary exact comparison against its
    # own reference separately.
    item=evidence(root)
    if (old["image"]!=item["reference"] or new["image"]!=item["other"] or
            old["checks"].get("invariants")!=item["original"] or
            new["checks"].get("invariants")!=item["wide"]):
        raise ValueError("unexpected cross-configuration signature")
    def remaining(x):
        return dict(x,checks={k:v for k,v in x["checks"].items() if k!="invariants"})
    compare_runtime(remaining(old),remaining(new))


def receipt(key,root=ROOT):
    if key not in KEYS[1:]:
        raise ValueError(key)
    mapping=evidence(root)
    doc=probe(key,root=root)
    ref=probe(WIDE,root=root)
    if doc["fields"]!=ref["fields"] or doc["invariants"]!=mapping["wide"]:
        raise ValueError("edited kernel changed the expected proc fields")
    names=[key] if key!=WIDE else KEYS[:2]
    files=[INIT,"guest/work.py","tools/schema_probe.py",str(RESULT/"comparison.json"),
           *[str(SOURCE/f) for f in LINUX]]
    for name in names:
        files.extend([str(LOG/name/"inputs.json"),str(LOG/name/"serial.txt"),str(RESULT/(name+".json"))])
    return dict(comparison=tag(mapping),capture=tag(doc)),files


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("builds",nargs="+",choices=KEYS)
    p.add_argument("--runtime",type=Path)
    p.add_argument("--source",type=Path,help="verify the release sources and record the configuration projection")
    args=p.parse_args()
    with ThreadPoolExecutor(2) as t:
        for d in t.map(lambda k:probe(k,args.runtime),args.builds):
            print(d["build"],d["invariants"],sum(map(len,d["fields"].values())),flush=True)
    if args.source:
        print("Verified proc layout projection",tag(evidence(ROOT,args.source)))


if __name__=="__main__":
    main()
