# SPDX-License-Identifier: GPL-2.0-only
"""Add PostgreSQL and its client utilities to the workload guest."""
import os
from pathlib import Path
import re
import subprocess
from provenance import ROOT

JOBS=("pgread","pgwrite","pggroup","pgbackup")
TITLES=("PostgreSQL indexed reads","PostgreSQL durable updates","Grouped SQL totals","Logical backup and restore")


def install(prefix,files,add):
    lib=prefix/"usr/lib/x86_64-linux-gnu"
    env=dict(os.environ,LC_ALL="C",LD_LIBRARY_PATH=str(lib))
    def program(path):
        add(path.relative_to(prefix),path.read_bytes(),0o100755)
        deps=subprocess.check_output(["ldd",path],text=True,env=env)
        if "not found" in deps:
            raise ValueError(deps)
        for item in re.findall(r"(?:=> |^\s*)(/[^ \t\n]+) \(",deps,re.MULTILINE):
            p=Path(item)
            target=("lib/x86_64-linux-gnu/"+p.name) if p.is_relative_to(lib) else str(p).lstrip("/")
            if target not in files:
                add(target,p.read_bytes(),0o100755)

    core=prefix/"usr/lib/postgresql/17"
    for name in ("pg_ctl","initdb","postgres","pgbench","pg_dump","pg_restore","psql"):
        program(core/"bin"/name)
    for name in ("plpgsql","dict_snowball","libpqwalreceiver"):
        program(core/"lib"/(name+".so"))
    for p in sorted((prefix/"usr/share/postgresql/17").rglob("*")):
        if p.is_file() and not p.is_symlink() and "man" not in p.parts:
            add(p.relative_to(prefix),p.read_bytes())
    for name in ("UTC","Etc/UTC"):
        path="usr/share/zoneinfo/"+name
        add(path,(Path("/")/path).read_bytes())
    for key,row in (("etc/passwd",b"postgres:x:900:900:Lab:/data/pg:/bin/sh\n"),
                    ("etc/group",b"postgres:x:900:\n")):
        mode,txt=files[key]
        files[key]=(mode,txt+row)
    mode,seq=files["init"]
    marker=b'echo "LENS READY $mode $names"'
    seq=seq.replace(marker,b'python3.13 /bench/pg.py start\n'+marker)
    seq=seq.replace(b'/bin/sh /bench/job.sh',b'python3.13 /bench/pg.py')
    seq=seq.replace(b'umount /data',b'python3.13 /bench/pg.py stop\numount /data')
    if any(q not in seq for q in (b"pg.py start",b"pg.py stop",b'pg.py "$name"')):
        raise ValueError("guest launch changed")
    files["init"]=(mode,seq)
    files["bench/ids"]=(0o100644,("\n".join(["noop",*JOBS])+"\n").encode())
    add("bench/pg.py",(ROOT/"guest/pg.py").read_bytes(),0o100755)
