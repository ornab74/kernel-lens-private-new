"""Make compact interactive plans and independently replay them with the exported CPU writer."""
from argparse import ArgumentParser
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from shared import check,encode,filehash,read_program,record,save,sha
from .target import HERE,BASE,active

WRITER = HERE/"emit"
BUILD = HERE/"build.json"


def encode_plan(plan):
    from portable.export import pack_plan
    from .engine import allowed
    return b"LIV1"+pack_plan(allowed(plan))[4:]


def build(folder,static):
    from portable.export import BUILD as FLAGS,OPS,header
    active()
    dest = folder/"emit"
    data = header()
    for key in ("byte","size","token","line"):
        data+=f"#define OP_{key.upper()} {OPS.index(key)}\n".encode()
    save(folder/"model.h",data)
    flags = FLAGS+(["-static"] if static else ["-fPIE","-pie"])
    subprocess.run(["gcc",*flags,"-I",folder,HERE/"emit.c","-o",dest],check=True)
    return dest


def install(create):
    active()
    with TemporaryDirectory() as tmp:
        exe = build(Path(tmp),False)
        record(WRITER,exe.read_bytes(),create)
    if create:
        WRITER.chmod(0o700)
    inputs = "live/emit.c live/distribute.py live/transfer.json portable/emit.c portable/export.py".split()
    record(BUILD,encode(dict(inputs={k:filehash(BASE/k) for k in inputs},writer=filehash(WRITER),
                             compiler=subprocess.check_output(["gcc","--version"],text=True).splitlines()[0])),create)
    print("Interactive writer",WRITER.stat().st_size,"bytes",filehash(WRITER))


def inventory(group,create):
    from reader import decode
    from blocks import proposal
    from .examples import visible
    from .protocol import observe
    from .score import output
    from portable.export import pack_plan
    from program import parse
    check(filehash(WRITER)==json.loads(BUILD.read_bytes())["writer"],"unexpected writer")
    proof = HERE/(group+"-rebuild.json")
    checks = json.loads(proof.read_bytes())["applications"]
    apps = {}
    with TemporaryDirectory() as tmp:
        static = build(Path(tmp),True)
        for name,item in checks.items():
            folder = output(group,name)
            reply = json.loads((folder/"reply.json").read_bytes())
            expected = read_program(folder/"app")
            plan = proposal(reply["text"])
            packed = encode_plan(plan)
            check(item["image"]==sha(expected) and decode(expected)==plan,"wrong application")
            record(HERE/"plans"/group/(name+".liv"),packed,create)
            for w in (WRITER,static):
                result = subprocess.run([w],input=packed,capture_output=True,check=True,timeout=5)
                check(result.stdout==expected and not result.stderr,"wrong portable bytes")
            p = Path(tmp)/name
            save(p,result.stdout,True)
            for rows in visible(name):
                check(observe(p,rows)[0]["ok"],"mistimed portable output")
            apps[name] = dict(file=sha(expected),plan=sha(packed),bytes=len(packed))
        for source in ("size a","byte b 0","token c","nl"):
            example = pack_plan(parse("PROGRAM\n"+source+"\nstop\nEND"))
            for raw in (example,b"LIV1"+example[4:]):
                p = subprocess.run([WRITER],input=raw,timeout=5,capture_output=True)
                check(p.returncode and not p.stdout,"wrong input vocabulary accepted")
    record(HERE/(group+"-portable.json"),encode(dict(writer=filehash(WRITER),rebuild=filehash(proof),
                                                       applications=apps)),create)
    print(group,len(apps),"portable identities and interactive examples")


if __name__=="__main__":
    from .target import select
    select()
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("operation",choices=("build","static","assistant","local"))
    cli.add_argument("--output",type=Path)
    cli.add_argument("--create",action="store_true")
    args = cli.parse_args()
    if args.operation=="build":
        install(args.create)
    elif args.operation=="static":
        check(args.output is not None,"provide a new file for the static writer")
        with TemporaryDirectory() as dest:
            save(args.output,build(Path(dest),True).read_bytes(),True)
    else:
        inventory(args.operation,args.create)
