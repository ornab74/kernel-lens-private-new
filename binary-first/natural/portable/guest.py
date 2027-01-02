"""Recreate the learned action writer test inside pinned, isolated Linux guests."""
from argparse import ArgumentParser
import gzip
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from shared import ROOT, check, encode, filehash, read_program, record, save, sha
from .catalog import GROUPS, examples
from .export import HERE, build, pack_plan

LOCATIONS = json.loads((HERE/"images.json").read_bytes())
KERNELS = LOCATIONS["kernels"]
BASE = ROOT.parents[1]/"kernel-system/builds/base/bzImage"
SPECIAL = "6.12.123"
OPTIONS = ["-nodefaults","-no-user-config","-display","none","-monitor","none",
           "-serial","stdio","-nic","none","-no-reboot","-machine","pc,accel=tcg",
           "-cpu","max","-smp","1","-m","768M","-rtc","base=2027-01-01T00:00:00,clock=vm",
           "-append","console=ttyS0,115200 panic=1 loglevel=4 kunit.enable=0 -- proof"]
FLAGS = ["-static","-O2","-std=c11","-Wall","-Wextra","-Werror","-Wl,--build-id=none","-s"]
BIND = ("guest.py","images.json","init.c","export.py","emit.c","catalog.py","PLAN.md")
ARCHIVE = HERE/"boots"


def prepare(tmp):
    supervisor = tmp/"init"
    subprocess.run(["gcc",*FLAGS,HERE/"init.c","-o",supervisor,"-lcrypto"],check=True)
    worker = build(tmp,True)
    return {"init":supervisor.read_bytes(),"emit":worker.read_bytes()}


def cpio(files):
    """Newc archive with only two executable files. No host disk is passed to QEMU."""
    raw, entries = bytearray(), {}
    def add(name,mode,data=b"",major=0,minor=0):
        z = name.encode("ascii")+b"\0"
        fields = (len(entries)+1,mode,0,0,2 if mode==0o40755 else 1,0,len(data),0,0,major,minor,len(z),0)
        raw.extend(b"070701"+"".join(f"{x:08x}" for x in fields).encode()+z)
        raw.extend(bytes(-len(raw)%4))
        raw.extend(data)
        raw.extend(bytes(-len(raw)%4))
        entries[name] = dict(mode=oct(mode),size=len(data),sha256=sha(data))
    add("dev",0o40755)
    add("dev/console",0o20600,major=5,minor=1)
    add("dev/null",0o20666,major=1,minor=3)
    for name,data in sorted(files.items()):
        executable = name in ("init","emit")
        check(executable == data.startswith(b"\x7fELF"), "unexpected executable")
        add(name,0o100755 if executable else 0o100444,data)
    add("TRAILER!!!",0)
    raw.extend(bytes(-len(raw)%512))
    return raw,entries


def test_data(sample, large):
    tests = sample.examples()
    if large:
        if sample.extra:
            from extra.data import contracts
        else:
            from study.validate import contracts
        tests += [(x,y) for name,x,y in contracts(sample.target) if name=="workload"]
    check(len(tests)==2+int(large) and all(y[0]==0 for x,y in tests),"guest case selection")
    return tests


def dataset(groups,large):
    files, instances, rows, seen = {}, [], [], {}
    for group in groups:
        available = json.loads((HERE/(group+".json")).read_bytes())["applications"]
        for ex in examples(group):
            key = group+"-"+ex.name
            serial = len(rows)
            contract = ex.extra,ex.target
            if contract not in seen:
                number = len(seen)
                tests = test_data(ex,large)
                for i,(x,(_,y)) in enumerate(tests):
                    files[f"i{number}_{i}"] = x
                    files[f"o{number}_{i}"] = y
                seen[contract] = number,sum(len(y[1]) for x,y in tests)
            number,size = seen[contract]
            answer = read_program(ex.folder/"app")
            plan = (HERE/"plans"/group/(ex.name+".act")).read_bytes()
            check(plan == pack_plan(ex.plan) and sha(plan)==available[ex.name]["plan"],"wrong plan")
            check(sha(answer)==available[ex.name]["application"],"different native image")
            files["p"+str(serial)] = plan
            rows.append(dict(name=key,plan=sha(plan),digest=sha(answer),data=number,bytes=size))
            instances.append(answer)
    n = 2+int(large)
    files["inventory"] = (f"{len(rows)} {n}\n"+"".join(f"{r['name']} {r['digest']} {r['data']}\n"
                                                            for r in rows)).encode("ascii")
    return files,instances,rows,n


def make(tools,groups,large):
    inputs,excluded,rows,n = dataset(groups,large)
    raw,entries = cpio({**tools,**inputs})
    check(all(app not in raw for app in excluded),"application image present before generation")
    meta = dict(jobs=rows,cases=n,files=entries,archive=sha(raw),bytes=len(raw),
                excluded=len(excluded),unique_elves=len(set(excluded)))
    return raw,meta


def verify_console(raw,version,plan):
    text = raw.decode("utf8","replace").replace("\r","")
    observed = [x for x in text.splitlines() if x.startswith("PROOF ")]
    check(observed and observed[0].startswith("PROOF LINUX "+version), "unexpected kernel release")
    jobs,n = plan["jobs"],plan["cases"]
    expected = [f"PROOF APP {q['name']} {q['digest']} {n} {q['bytes']}" for q in jobs]
    expected.append(f"PROOF DONE {len(jobs)} {n*len(jobs)}")
    check(observed[1:]==expected and "PROOF FAIL" not in text and "Kernel panic" not in text,
          "guest failed to complete its exact manifest")
    return dict(release=observed[0].split()[-1],programs=len(jobs),tests=n*len(jobs),bytes=sum(q["bytes"] for q in jobs),
                transcript=sha(raw))


def boot(tmp,kernel,initrd,version,plan,limit):
    qemu = Path(shutil.which("qemu-system-x86_64") or "")
    check(qemu.is_file(),"install qemu-system-x86")
    data = Path(os.environ.get("QEMU_DATA","/usr/share/qemu"))
    bios = data/"qboot.rom"
    params = [qemu,*OPTIONS,"-L",data,"-bios",bios,"-kernel",kernel,"-initrd",initrd]
    proc = subprocess.run(params,cwd=tmp,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                          timeout=limit)
    try:
        check(proc.returncode==0,"emulator process")
        verdict = verify_console(proc.stdout, version, plan)
    except ValueError:
        print(proc.stdout[-1100:].decode("utf8","replace"))
        raise
    verdict.update(qemu=filehash(qemu),firmware=filehash(bios),
                   qemu_version=subprocess.check_output([qemu,"--version"],text=True).splitlines()[0],
                   image=filehash(kernel))
    print(version,verdict["programs"],"programs",verdict["tests"],"verified checks",flush=True)
    return proc.stdout,verdict


def setup(groups):
    return dict(sources={name:filehash(HERE/name) for name in BIND},
                catalogs={g:filehash(HERE/(g+".json")) for g in groups}, options=OPTIONS, flags=FLAGS)


def run_all(images,path,limit,smoke=False):
    groups = ("assistant",) if smoke else GROUPS
    if not smoke:
        path.mkdir(parents=True,exist_ok=False)
    info = setup(groups)
    info["build"] = subprocess.check_output(["gcc","--version"],text=True).splitlines()[0]
    with TemporaryDirectory() as d:
        tmp = Path(d)
        tools = prepare(tmp)
        for large in (False,True):
            versions = ([SPECIAL] if large else [v for v in KERNELS if v!=SPECIAL]) if not smoke else [SPECIAL]
            raw,meta = make(tools,groups,large)
            image = tmp/f"{int(large)}.cpio"
            save(image,raw)
            del raw
            level = "workloads" if large else "examples"
            info[level] = meta
            for version in versions:
                kernel = BASE if smoke else (images/version).resolve()
                digest = LOCATIONS["base"] if smoke else KERNELS[version]
                check(filehash(kernel)==digest,"kernel digest "+version)
                raw,verdict = boot(tmp,kernel,image,version,meta,limit)
                if not smoke:
                    record(path/(version+".log.gz"), gzip.compress(raw,mtime=0),True)
                    info[version] = verdict
            if smoke:
                return
    record(path/"observations.json",encode(info),True)
    verify(path)


def verify(path):
    data = json.loads((path/"observations.json").read_bytes())
    check(all(data[k]==v for k,v in setup(GROUPS).items()),"different guest test protocol")
    for workload in (False,True):
        plan = data["workloads" if workload else "examples"]
        files,excluded,rows,n = dataset(GROUPS,workload)
        check(rows==plan["jobs"] and n==plan["cases"] and plan["excluded"]==len(excluded)
              and plan["unique_elves"]==len(set(excluded)), "guest inventory mismatch")
        check(set(name for name,row in plan["files"].items() if row["mode"]=="0o100755")=={"emit","init"},
              "incorrect executable inventory")
        for name,raw in files.items():
            check(plan["files"][name]==dict(mode="0o100444",sha256=sha(raw),size=len(raw)),"input hash")
    for version in KERNELS:
        level = "workloads" if version==SPECIAL else "examples"
        raw = gzip.decompress((path/(version+".log.gz")).read_bytes())
        result = verify_console(raw,version,data[level])
        check(data[version]["image"]==KERNELS[version] and all(data[version][k]==v for k,v in result.items()),
              "changed guest observation")
    print("checks across six Linux releases",sum(data[v]["tests"] for v in KERNELS))


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("smoke","run","verify"))
    cli.add_argument("--images",type=Path)
    cli.add_argument("--output",type=Path,default=ARCHIVE)
    cli.add_argument("--timeout",type=int,default=1800)
    args = cli.parse_args()
    if args.action=="verify":
        verify(args.output)
    else:
        if args.action=="run" and not args.images:
            cli.error("--images with six verified kernels is required")
        run_all(args.images, args.output.resolve(), args.timeout,args.action=="smoke")
