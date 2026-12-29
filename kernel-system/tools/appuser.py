# SPDX-License-Identifier: GPL-2.0-only
"""Build the independent applications guest without changing the main panel."""
import os
from pathlib import Path
import re
import subprocess
from provenance import ROOT, digest

JOBS = ("kbuild","repack","aio","ring","keepalive","connect","threads")


def install(src, obj, extras, files, add, executable):
    if digest(obj/".config") != digest(ROOT/"config/linux.config"):
        raise ValueError("use the experiment's x86-64 build tools and headers")
    if not (obj/"Module.symvers").is_file():
        raise ValueError("complete a standard kernel build first")
    # Host tools and includes mirror the upstream install-extmod-build selection.
    def copy(p, base):
        rel=p.relative_to(base).as_posix()
        if p.is_symlink() or not p.is_file():
            return
        add("linux/"+rel,p.read_bytes(),0o100755 if p.stat().st_mode & 0o111 else 0o100644)

    for folder in ("include","arch/x86/include","scripts"):
        for f in sorted((src/folder).rglob("*")):
            if folder=="scripts" and set(f.relative_to(src).parts[1:-1]) & {"atomic","dtc","kconfig","package"}:
                continue
            copy(f,src)
    for f in [src/"Makefile",*sorted((src/"arch/x86").glob("Makefile*"))]:
        copy(f,src)
    for p in ("include/generated","arch/x86/include/generated"):
        for f in sorted((obj/p).rglob("*")):
            copy(f,obj)
    for p in ("Module.symvers","include/config/auto.conf","include/config/kernel.release","scripts/module.lds"):
        copy(obj/p,obj)
    for n in ("nm","readelf","objcopy","objdump","strip","mawk"):
        executable("/usr/bin/"+n)
    add("usr/bin/awk","mawk",0o120777)
    for name in ("kobject-example","kset-example"):
        add("fixture/modules/"+name+".c",(src/"samples/kobject"/(name+".c")).read_bytes())
    add("fixture/modules/Makefile","obj-m += kobject-example.o kset-example.o\n")

    lib=extras/"usr/lib/x86_64-linux-gnu"
    env=dict(os.environ,LC_ALL="C",LD_LIBRARY_PATH=f"{lib}:{lib}/ceph")
    def program(path, dest):
        add(dest,path.read_bytes(),0o100755)
        deps=subprocess.check_output(["ldd",path],env=env,text=True)
        if "not found" in deps:
            raise ValueError(deps)
        for name in re.findall(r"(?:=> |^\s*)(/[^ \t\n]+) \(",deps,re.MULTILINE):
            f=Path(name)
            loc="lib/x86_64-linux-gnu/"+f.name if f.is_relative_to(lib) else str(f).lstrip("/")
            if loc not in files:
                add(loc,f.read_bytes(),0o100755)

    for name in ("scripts/basic/fixdep","scripts/mod/modpost","tools/objtool/objtool"):
        program(obj/name,"linux/"+name)
    for path in ("usr/bin/fio","usr/bin/hackbench","usr/sbin/nginx"):
        program(extras/path,path)
    mode,seq=files["init"]
    seq=seq.replace(b'echo "LENS READY $mode $names"',
        b'cp -r /fixture/modules /data/modules\n'
        b'python3.13 /bench/apps.py prepare\n'
        b'nginx -p /tmp/ -c /bench/nginx.conf >/tmp/service.log 2>&1 &\n'
        b'server=$!\n'
        b'python3.13 /bench/apps.py ready || { cat /tmp/service.log; exit 1; }\n'
        b'echo "LENS READY $mode $names"')
    seq=seq.replace(b'/bin/sh /bench/job.sh',b'python3.13 /bench/apps.py')
    seq=seq.replace(b'umount /data',b'kill "$server"\nwait "$server" || true\numount /data')
    if b'kill "$server"' not in seq or b'job.sh' in seq:
        raise ValueError("incomplete guest script")
    files["init"]=(mode,seq)
    files["bench/ids"]=(0o100644,("\n".join(["noop",*JOBS])+"\n").encode())
    add("bench/apps.py",(ROOT/"guest/apps.py").read_bytes(),0o100755)
    add("bench/nginx.conf",(ROOT/"guest/nginx.conf").read_bytes())
