"""Pack a checked plan or export the fitted response function for a portable CPU writer."""
from argparse import ArgumentParser
import json
from pathlib import Path
from struct import pack
import subprocess
from tempfile import TemporaryDirectory

from blocks import proposal
from program import SIG, parse, validate
from shared import ROOT, check, encode, filehash, library, record, save, sha

HERE = ROOT/"portable"
OPS = sorted(SIG)
WRITER = HERE/"emit"
VALUE = {"v":0,"n":1,"s":2}
ENCODE = {"v":"B", "d":"B", "l":"H", "n":"q", "s":"H", "a":"B"}
BUILD = ["-O2","-std=c11","-Werror","-Wall","-Wextra","-fno-ident","-fstack-protector-strong",
         "-Wl,-z,noexecstack,-z,relro,-z,now,--build-id=none","-s"]


def pack_plan(plan):
    validate(plan)
    data = bytearray(pack("<4sHH",b"ACT1",len(plan.code),len(plan.strings)-1))
    for s in plan.strings[1:]:
        data.extend(pack("<H",len(s))+s)
    for a in plan.code:
        data.append(OPS.index(a.op))
        for t,(k,n) in zip(SIG[a.op],a.args,strict=True):
            if t == "v":
                data.append(VALUE[k])
            data.extend(pack("<"+ENCODE[k], n))
    check(len(data) < 131072,"plan size")
    return bytes(data)


def initializer(values):
    return "{"+",".join(map(str, values))+"}"


def factor(weights):
    """Group adjacent learned coefficients that are powers of two. Keep the intercept exactly."""
    base = weights[0]
    check(len(base) == base[0]+1 and base[0] <= 10 and all(not row[0] for row in weights[1:]), "interval shape")
    terms = []
    for col in range(1,len(base)):
        entries = [(i,w[col]) for i,w in enumerate(weights[1:]) if w[col]]
        if entries:
            bit, scale = entries[0]
            check(len(entries)<=8 and entries==[(bit+i,scale<<i) for i in range(len(entries))], "nonlinear column")
            mask = (1<<len(entries))-1
            check(scale*mask+base[col]<=255 and bit+len(entries)<=64, "byte range")
            terms.append(initializer([col-1,bit,mask,scale]))
    check(len(terms)<=8, "piece size")
    return initializer([base[0], len(terms), initializer(base[1:] or [0]), initializer(terms or ["{0,0,0,0}"])])


def header():
    lib,abi = library()
    model = json.loads((ROOT/"intervals.json").read_bytes())
    check(model["abi"] == filehash(ROOT/"lib/abi.json"),"wrong ABI")
    lines = ["/* Generated once from the validated coefficient file. */",
             f"#define NOPS {len(OPS)}", f"#define STATE_BYTES {abi['state_bytes']}",
             f"#define LIMIT_OFFSET {abi['addresses']['limit']}",
             "static const unsigned char entry[] = "+initializer(model["entry"])+";",
             "static const unsigned char services[] = {"]
    lines.extend("    "+",".join(map(str,lib[i:i+32]))+"," for i in range(0,len(lib),32))
    lines.extend(["};", "static const struct interval input[3][3] = {"])
    for unit in model["arguments"]:
        lines.append("    "+initializer(factor(unit[key]) for key in ("v","n","s"))+",")
    lines.extend(["};", "static const struct interval destination = "+factor(model["destination"])+";",
                  "static const struct action selector[NOPS] = {"])
    for op in OPS:
        role = json.dumps(SIG[op])
        terminal = int(op in ("stop","invalid"))
        location = abi["addresses"].get(op,0)
        left, right = factor(model["left"][op]), factor(model["right"][op])
        lines.append(f'    {{ {role}, {terminal}, {location}, {left}, {right} }}, /* {op} */')
    lines.extend(["};",""])
    return "\n".join(lines).encode("ascii")


def build(tmp, static):
    # No plan, prompts, example artifacts or task names are used in this process.
    dest = Path(tmp)
    save(dest/"model.h",header())
    flags = BUILD+(["-static"] if static else ["-fPIE","-pie"])
    executable = dest/"emit"
    subprocess.run(["gcc", *flags,"-I",dest,HERE/"emit.c","-o",executable],check=True)
    return executable


def install(create=False):
    with TemporaryDirectory() as tmp:
        file = build(tmp, False)
        contents = file.read_bytes()
    record(WRITER,contents,create)
    if create:
        WRITER.chmod(0o700)
    meta = dict(model=filehash(ROOT/"intervals.json"), library=filehash(ROOT/"lib/service.bin"),
                header=sha(header()), writer=sha(contents), size=len(contents),
                source=filehash(HERE/"emit.c"), export=filehash(HERE/"export.py"), flags=BUILD+["-fPIE","-pie"],
                compiler=subprocess.check_output(["gcc","--version"],text=True).splitlines()[0])
    record(HERE/"build.json",encode(meta),create)
    print(sha(contents), len(contents),"portable writer bytes")


def read_answer(file, kind):
    text = file.read_text()
    if kind == "flat":
        return parse(text)
    if kind == "reply":
        data = json.loads(text)
        source = data["model"] if isinstance(data.get("model"),dict) else data
        text = source["text"]
    return proposal(text)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="mode",required=True)
    compiler = sub.add_parser("build",help="rebuild the portable writer, development only")
    compiler.add_argument("--create",action="store_true")
    convert = sub.add_parser("pack",help="encode a saved answer as typed data")
    convert.add_argument("answer",type=Path)
    convert.add_argument("output",type=Path)
    convert.add_argument("--kind", choices=("reply","flat","expression"), default="reply")
    args = cli.parse_args()
    if args.mode=="pack":
        save(args.output,pack_plan(read_answer(args.answer,args.kind)))
    else:
        install(args.create)
