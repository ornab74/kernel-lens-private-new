#!/usr/bin/python3.13
# SPDX-License-Identifier: GPL-2.0-only
"""PostgreSQL 17 workload. Execute inside this study's disposable guest only."""
import os
from pathlib import Path
import re
import subprocess
import sys

BASE=Path("/data/pg")
PG=BASE/"cluster"
SOCK=BASE/"socket"
BIN="/usr/lib/postgresql/17/bin"
N=16384


def guest(step):
    if (not __debug__ or os.getuid()!=0 or not os.path.ismount("/data") or
        Path(__file__).resolve()!=Path("/bench/pg.py") or
        "lens_mode=" not in Path("/proc/cmdline").read_text()):
        raise RuntimeError("requires the study's own guest filesystem")
    if step=="start":
        BASE.mkdir(mode=0o700)
        os.chown(BASE,900,900)
    os.setgroups([])
    os.setgid(900)
    os.setuid(900)
    os.chdir(BASE)
    os.environ.update(HOME=str(BASE),PGHOST=str(SOCK),PGUSER="postgres",PGDATABASE="postgres",
                      PGPORT="5432",PGOPTIONS="-c jit=off",TMPDIR=str(BASE),TZ="UTC",
                      PATH=BIN+":/usr/bin:/bin")


def execute(*args):
    proc=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors="replace")
    if proc.returncode:
        print(proc.stdout[-2200:],flush=True)
        raise RuntimeError("guest program "+args[0]+" exited with "+str(proc.returncode))
    return proc.stdout.strip()


def sql(statement,database="postgres"):
    return execute("psql","-X","-q","-v","ON_ERROR_STOP=1","-d",database,"-A","-t","-c",statement)


def seed():
    SOCK.mkdir(mode=0o700)
    print("PG_VERSION "+execute("postgres","--version"),flush=True)
    execute("initdb","--no-sync","--locale=C","-E","UTF8","-D",PG,
            "--auth-local=peer","--auth-host=reject","--no-instructions")
    with (PG/"postgresql.conf").open("a") as f:
        f.write("""
listen_addresses = ''
unix_socket_directories = '/data/pg/socket'
unix_socket_permissions = 0700
max_connections = 16
shared_buffers = '32MB'
work_mem = '4MB'
max_wal_size = '128MB'
min_wal_size = '32MB'
max_wal_senders = 0
wal_level = minimal
autovacuum = off
max_parallel_workers_per_gather = 0
fsync = on
synchronous_commit = on
full_page_writes = on
jit = off
timezone = 'UTC'
""")
    execute("pg_ctl","-D",PG,"-l",BASE/"log","-w","-t","240","start")
    assert sql("select current_setting('fsync'), current_setting('synchronous_commit'),"
               "current_setting('full_page_writes'),inet_server_addr() is null")=="on|on|on|t"
    sql("""
CREATE TABLE accounts(id int PRIMARY KEY, grp int NOT NULL, balance int NOT NULL, note text NOT NULL);
INSERT INTO accounts SELECT i, i%101, i*3, repeat('item-'||i::text,5) FROM generate_series(1,16384) i;
CREATE INDEX cohort ON accounts(grp,id);
CREATE TABLE counters(client int PRIMARY KEY, balance bigint NOT NULL);
INSERT INTO counters VALUES(0,0),(1,0);
CREATE TABLE moves(client int NOT NULL, delta int NOT NULL);
ANALYZE;
""")
    sql("CHECKPOINT")
    assert sql("SELECT count(*),sum(balance) FROM accounts")==f"{N}|{3*N*(N+1)//2}"
    (BASE/"lookup.sql").write_text("\\set i random(1,16384)\nSELECT balance,note FROM accounts WHERE id=:i;\n")
    (BASE/"write.sql").write_text("""
BEGIN;
UPDATE counters SET balance=balance+3 WHERE client=:client_id;
INSERT INTO moves VALUES(:client_id,3);
COMMIT;
""")
    print("PG_READY local 16384 fsync-on synchronous-commit-on",flush=True)


def pgbench(filename,clients,per_client):
    counts=execute("pgbench","-n","-M","prepared","-j","1","-c",str(clients),"-t",str(per_client),
                   "--random-seed=60124","-f",filename,"postgres")
    n=clients*per_client
    m=re.search(r"number of transactions actually processed:\s*(\d+)(?:/(\d+))?",counts)
    errs=re.search(r"number of failed transactions:\s*(\d+)",counts)
    if (not m or int(m[1])!=n or (m[2] and int(m[2])!=n) or (errs and int(errs[1]))):
        print(counts,flush=True)
        raise RuntimeError("pgbench count or transaction failure")
    return n


def point():
    n=pgbench("lookup.sql",4,128)
    expected=[f"{i}|{3*i}|"+("item-"+str(i))*5 for i in (1,33,1001,16384)]
    assert sql("SELECT id,balance,note FROM accounts WHERE id IN (1,33,1001,16384) ORDER BY id").splitlines()==expected
    return str(n)+"-lookups"


def commit():
    n=pgbench("write.sql",2,32)
    assert sql("SELECT client,balance FROM counters ORDER BY client")=="0|96\n1|96"
    assert sql("SELECT client,count(*),sum(delta) FROM moves GROUP BY client ORDER BY client")=="0|32|96\n1|32|96"
    return str(n)+"-commits"


def groups():
    expected=[f"{g}|{len(values)}|{sum(values)}|{max(values)}"
              for g in range(101) for values in [[3*i for i in range(g or 101,N+1,101)]]]
    body="SELECT grp,count(*),sum(balance),max(balance) FROM accounts GROUP BY grp ORDER BY grp;"
    assert sql(body*6).splitlines()==expected*6
    return "606-aggregates"


def backup():
    execute("pg_dump","-Fc","-Z","1","-t","public.accounts","-f","accounts.dump","postgres")
    sql("CREATE DATABASE restored TEMPLATE template0")
    execute("pg_restore","--exit-on-error","-d","restored","accounts.dump")
    rows=sql("SELECT id,grp,balance,note FROM accounts ORDER BY id","restored").splitlines()
    assert len(rows)==N
    for i,row in enumerate(rows,1):
        assert row==f"{i}|{i%101}|{i*3}|"+("item-"+str(i))*5
    return str(N)+"-restored"


if __name__=="__main__":
    step=sys.argv[1]
    guest(step)
    try:
        if step=="start":
            seed()
        elif step=="stop":
            execute("pg_ctl","-D",PG,"-m","fast","-t","240","-w","stop")
            assert not (PG/"postmaster.pid").exists()
            print("PG_STOPPED",flush=True)
        else:
            result={"pgread":point,"pgwrite":commit,"pggroup":groups,"pgbackup":backup}[step]()
            print("CHECK",step,result,flush=True)
    except Exception:
        if (BASE/"log").exists():
            print((BASE/"log").read_text()[-1500:],flush=True)
        raise
