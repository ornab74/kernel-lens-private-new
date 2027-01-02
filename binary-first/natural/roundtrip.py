#!/usr/bin/env python3
"""Lift an existing Proof image to two C forms and re-predict it from the decoded plan.

Without tests this only reads data. With tests the generated copy and optional
independent C builds run in a private directory. The input file is never executed.
"""
from argparse import ArgumentParser
import json
from pathlib import Path
import platform
from random import Random
from statistics import median
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from shared import ROOT,check,encode,filehash,read_program,save,sha


def bounded(path,n):
    with path.open("rb") as f:
        data = f.read(n+1)
    check(len(data)<=n,f"{path} exceeds {n} bytes")
    return data


def target(raw):
    # Use the suffix only to select a decoder. That decoder must check the entire image.
    candidates = [(ROOT,"batch"),(ROOT/"live","interactive")]
    matches = [kind for folder,kind in candidates if raw.endswith((folder/"lib/service.bin").read_bytes())]
    check(len(matches)==1,"not a supported Proof service library")
    if matches[0]=="interactive":
        from live.target import select
        select()
    return matches[0]


def inputs(args,live):
    from live.protocol import transcript,flatten,receipt
    inputs = []
    for x,y in args.case:
        a,b = bounded(x,16<<20),bounded(y,32<<20)
        inputs.append((a,b,None,dict(input=sha(a),expected=sha(b),size=len(a),length=len(b))))
    for path in args.session:
        check(live,"session tests require an interactive image")
        rows = transcript(json.loads(bounded(path,1<<20)))
        inputs.append((*flatten(rows),rows,receipt(rows)))
    return inputs


def reconstruct(raw,live):
    from direct import image
    from reader import decode,describe
    from readable import lift
    from program import display
    from recover import recover
    if live:
        from live.distribute import encode_plan
    else:
        from portable.export import pack_plan as encode_plan
    durations = {}

    def measure(phase,fn,*items):
        start = perf_counter_ns()
        result = fn(*items)
        durations[phase] = perf_counter_ns()-start
        return result

    plan = measure("decode",decode,raw)
    packet = measure("pack",encode_plan,plan)
    rebuilt = measure("predict_image",image,plan)
    check(raw==rebuilt,"learned round trip changed the image")
    plain = measure("recover",recover,raw)
    readable,graph = measure("structure",lift,raw)
    files = {"operations.txt":display(plan).encode(),"readable.c":readable,"recovered.c":plain,
             ("plan.liv" if live else "plan.act"):packet}
    return rebuilt,packet,files,dict(image=describe(raw),graph=graph,elapsed_ns=durations)


def materialize(work,live,packet,expected,files,compilers):
    from check import build
    code = ROOT/("live" if live else "portable")
    writer = read_program(code/"emit")
    check(sha(writer)==json.loads((code/"build.json").read_bytes())["writer"],"writer digest")
    save(work/"emit",writer,True)
    began = perf_counter_ns()
    result = subprocess.run([work/"emit"],input=packet,capture_output=True,timeout=10,check=True)
    elapsed = perf_counter_ns()-began
    check(result.stdout==expected and not result.stderr,"portable round trip changed the image")
    save(work/"native",result.stdout,True)
    targets,builds = ["native"],{}
    for cc in compilers:
        for title in ("readable","recovered"):
            key = title+"-"+cc
            began = perf_counter_ns()
            build(cc,files[title+".c"],work/key)
            builds[key] = dict(ns=perf_counter_ns()-began,sha256=filehash(work/key))
            targets.append(key)
    return targets,dict(writer_sha256=sha(writer),writer_process_ns=elapsed,rebuilds=builds)


def time_case(work,exe,case):
    from check import run
    from live.protocol import check_pipe
    x,y,rows,_ = case
    if rows is None:
        start = perf_counter_ns()
        status,answer = run(work/exe,x,timeout=10)
        elapsed = perf_counter_ns()-start
        check((status,answer)==(0,y),f"{exe} output mismatch, exit {status}, SHA-256 {sha(answer)}")
        return dict(process=elapsed)
    replies,elapsed = check_pipe(work/exe,rows,timeout=10)
    result = dict(process=elapsed)
    if replies:
        result["first"] = replies[0]
    if len(replies)>1:
        result["subsequent_median"] = median(replies[1:])
    return result


def exercise(work,executables,cases,repeat):
    rng = Random(10003)
    results = []
    for index,case in enumerate(cases):
        rows = []
        for r in range(repeat):
            order = rng.sample(executables,len(executables))
            try:
                samples = {key:time_case(work,key,case) for key in order}
            except ValueError as e:
                raise ValueError(f"case {index+1} at round {r+1} failed, {e}") from e
            rows.append(dict(order=order,ns=samples))
        stats = {key:{label:median(row["ns"][key][label] for row in rows)
                      for label in rows[0]["ns"][key]} for key in executables}
        results.append(dict(test=case[3],observations=rows,median_ns=stats))
        print("Case",index+1,"passed",repeat,"rounds • process medians in μs",
              "  ".join(f'{name} {stats[name]["process"]/1000:.2f}' for name in executables))
    return results


def run(args):
    check(not args.output.exists(),"use a new output directory")
    check(1<=args.rounds<=100,"rounds must be in [1,100]")
    check(len(set(args.cc))==len(args.cc),"repeated compiler")
    check(args.case or args.session or (not args.cc and args.rounds==1),"provide --case or --session for execution")
    raw = read_program(args.image)
    kind = target(raw)
    live = kind=="interactive"
    cases = inputs(args,live)
    image,packet,files,meta = reconstruct(raw,live)
    meta.update(target=kind,files={k:sha(v) for k,v in files.items()},ran=False)
    if cases:
        check(platform.machine()=="x86_64" and platform.system()=="Linux","execution needs Linux x86-64")
        with TemporaryDirectory() as d:
            work = Path(d)
            executables,receipt = materialize(work,live,packet,image,files,args.cc)
            measurements = exercise(work,executables,cases,args.rounds)
        meta.update(ran=True,rounds=args.rounds,execution=receipt,checks=measurements)
    args.output.mkdir(mode=0o700)
    for name,data in files.items():
        save(args.output/name,data)
    save(args.output/"roundtrip.json",encode(meta))
    print(kind,meta["image"]["actions"],"actions •",len(packet),"plan bytes • byte-exact image",sha(raw))
    if not cases:
        print("Decoded only. No program was executed.")


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("image",type=Path,help="Proof ELF file, execute permission is unnecessary")
    cli.add_argument("output",type=Path,help="new directory for both C sources, operations, plan and report")
    cli.add_argument("--case",type=Path,nargs=2,action="append",default=[],metavar=("INPUT","EXPECTED"),
                     help="run the re-emitted app on these bytes and compare output and status")
    cli.add_argument("--session",type=Path,action="append",default=[],help="test command and reply pairs on open pipes")
    cli.add_argument("--cc",choices=("gcc","tcc"),action="append",default=[],help="also verify both C forms")
    cli.add_argument("--rounds",type=int,default=1,help="repeat each supplied check 1–100 times")
    try:
        run(cli.parse_args())
    except (OSError,ValueError,subprocess.SubprocessError) as error:
        cli.error(str(error))
