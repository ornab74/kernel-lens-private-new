#!/usr/bin/env python3
"""Check a Proof distribution without downloading models or using the network."""
from argparse import ArgumentParser
import os
import subprocess
import sys

from shared import ROOT,check,save,filehash,read_program,sha

BASE = ROOT.parents[1]
HERE = "binary-first/natural"
INPUTS = ("inputs/png.gz","inputs/requests.tsv.gz","inputs/sort.gz","inputs/symbols.tsv.gz",
          "table/symbols.tsv.gz","wide/inputs/find.gz")
FILES = ["LICENSE",*("binary-first/apps/"+f for f in INPUTS)]
LIST = ROOT/"RELEASE.sha256"
ASSISTANT = ("assistant","live-assistant")
OPTIONS = ("check","examples","replay","extended","manifest")


def manifest(create):
    """Keep the manifest independent of mtimes, compressions and Git object IDs."""
    if create:
        paths = [HERE,*FILES]
        subprocess.run(["git","diff","--quiet","HEAD","--",*paths],cwd=BASE,check=True)
        tree = subprocess.check_output(["git","ls-tree","-r","--name-only","-z","HEAD","--",*paths],cwd=BASE)
        names = sorted(s for s in tree.decode().split("\0") if s and s!=HERE+"/RELEASE.sha256")
        save(LIST,"".join(filehash(BASE/k)+"  "+k+"\n" for k in names).encode())
    names = set()
    size = 0
    for row in LIST.read_text().splitlines():
        digest,name = row.split("  ",1)
        path = BASE/name
        check(name not in names and name!=HERE+"/RELEASE.sha256","repeated entry")
        check(name in FILES or name.startswith(HERE+"/"),"out-of-scope entry")
        check((path.resolve()==path and path.is_file()),"missing file or symlink "+name)
        check(digest==filehash(path),"content mismatch "+name)
        size+=path.stat().st_size
        names.add(name)
    check(set(FILES+[HERE+"/"+n for n in ("Proof.html","verify.py","README.md","backup/manifest.json")])<=names,
          "missing release files")
    print(len(names),"file digests",size,"bytes •",filehash(LIST),flush=True)


def inspect(group):
    """In a fresh Python process, consume only the application and its ABI resources."""
    interactive = group.startswith("live-")
    if interactive:
        from live.target import select
        select()
        from live.distribute import encode_plan
    else:
        from portable.export import pack_plan as encode_plan
    from direct import image
    from reader import decode
    from recover import recover
    from readable import lift
    from replication.examine import apps

    counts = []
    for key,folder,_,_,digest in apps(group):
        raw = read_program(folder/"app")
        plan = decode(raw)
        check(sha(raw)==digest and image(plan)==raw,"writer round trip "+key)
        path = (ROOT/"live/plans"/group[5:]/(key+".liv") if interactive else
                folder/"plan.act" if group=="repairs" else ROOT/"portable/plans"/group/(key+".act"))
        check(encode_plan(plan)==path.read_bytes(),"wrong plan "+key)
        check(recover(raw)==(folder/"recovered.c").read_bytes(), "labelled C "+key)
        check(lift(raw)[0]==(folder/"readable.c").read_bytes(), "structured C "+key)
        counts.append(len(raw))
    print(group,len(counts),"images",sum(counts),"bytes checked from binary to plans and both C forms")


def python(args,display=True):
    cmd = [sys.executable,"-B",*args.split()]
    if display:
        print("+",args,flush=True)
    env = dict(os.environ,OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",VERIFY_C="1",
               PYTHONDONTWRITEBYTECODE="1")
    subprocess.run(cmd,cwd=ROOT,env=env,check=True)


def modules(rows):
    for row in rows:
        python("-m "+row)


def replay():
    for item in ("build_lib.py","train.py","fit_intervals.py","certify.py"):
        python(item)
    modules(["unittest -q","development.audit","study.validate native","study.validate rebuild",
             "study.readability assistant","extra.baseline","extra.data",
             "extra.verify assistant native","extra.verify assistant rebuild",
             "live.prepare","live.baseline","live.fixtures","live.score assistant native",
             "live.score assistant rebuild","study.collect verify","extra.collect verify",
             "live.collect verify","repair.collect study","repair.collect extra",
             "study.evaluate native","study.evaluate rebuild","study.readability autonomous",
             "extra.verify autonomous native","extra.verify autonomous rebuild",
             "repair.evaluate native","repair.evaluate rebuild","dialect.freeze","dialect.evidence native",
             "dialect.evidence rebuild","dialect.measure summary","live.score local native",
             "live.score local rebuild","portable.export build","live.distribute build",
             "portable.catalog assistant","portable.catalog autonomous","portable.catalog supplement",
             "live.distribute assistant","live.distribute local","study.bench verify","study.aggregate",
             "extra.measure summary","repair.measure summary","portable.latency summary",
             "live.measure summary","cached.bench summary","viewer.audit"])
    for kind in ("batch","live"):
        modules([f"paired.score {kind} native",f"paired.score {kind} rebuild",f"paired.measure {kind} summary"])
    modules(["syntax.evidence native","syntax.evidence rebuild","syntax.measure summary"])


def main():
    from replication.examine import GROUPS
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("phase",nargs="?",choices=OPTIONS,default="check",
                     help="check hashes and saved evidence, examples for 32 assistant images only, "
                          "replay for native and compiler runs, extended for the additional corpus, "
                          "manifest to generate a new release file list from committed sources")
    cli.add_argument("--browser",action="store_true",help="also exercise offline Chromium with Playwright")
    cli.add_argument("--images",choices=GROUPS,help="internal single-target image inspection")
    args = cli.parse_args()
    try:
        if args.images:
            inspect(args.images)
            return
        if args.phase=="manifest":
            manifest(True)
            return
        partial = args.phase=="examples"
        if not partial:
            manifest(False)
        for group in (ASSISTANT if partial else GROUPS):
            python("verify.py --images "+group,False)
        if not partial:
            modules(["portable.guest verify","portable.extended interactive verify","portable.extended repairs verify",
                     "replication.examine audit all","dialect.evidence audit","paired.collect verify",
                     "paired.score batch audit","paired.score live audit","paired.compare",
                     "syntax.evidence audit","syntax.report","viewer.bundle"])
            python("scorecard.py")
        if args.phase in ("replay","extended"):
            replay()
        if args.phase=="extended":
            modules(["replication.corpus check"]+["replication.examine replay "+group for group in GROUPS])
            modules(["dialect.evidence replicate","paired.score batch replicate","paired.score live replicate",
                     "syntax.evidence replicate"])
        if args.browser:
            python("-m viewer.test_ui"+(" --demo" if partial else ""))
        print("Completed",args.phase)
    except (OSError,ValueError,subprocess.CalledProcessError) as e:
        cli.exit(1,f"Verification stopped. {e}\n")


if __name__=="__main__":
    main()
