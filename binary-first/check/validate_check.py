"""Compare both readers with the independent specification and real executions."""

from argparse import ArgumentParser
from hashlib import sha256, shake_256
from itertools import chain
import json
import os
from pathlib import Path
from struct import pack_into
import subprocess
import sys
from tempfile import TemporaryDirectory

import checker
from checker import CHECK, HERE, ITEM, LEVELS, require
from reference import accepts

sys.path.insert(0, str(HERE.parent/"batch"))
import validate_batch as previous  # noqa: E402
from validate_batch import WRITER, WORDS, words, review, child, digest, chunks  # noqa: E402


RESULT = HERE/"evidence.json"
RAMP = LEVELS+LEVELS[::-1]+shake_256(b"proof-check-ramp").digest(4096-512+15)
EXAMPLE = (previous.HERE/"example.txt").read_bytes().splitlines()[0]
ORACLE = (previous.HERE/"expected-001.u8").read_bytes()


def sources():
    record = json.loads(previous.RESULT.read_bytes())
    require(record["sources"] == previous.sources() and not record["errors"]
            and CHECK.read_bytes() == checker.build(), "different source or program")
    names = ["PLAN.md","checker.py","proof-check","reference.py","validate_check.py",
             "../batch/proof-batch","../batch/evidence.json","../batch/validate_batch.py",
             "../batch/example.txt","../batch/expected-001.u8","../words/proof-words",
             "../words/validate_words.py","../lanes/review.py","../lab/raster.py"]
    return {k:digest((HERE/k).read_bytes()) for k in names}


def primitives():
    for name in ("invert","double","halve","add","subtract"):
        for n in (range(1,256) if name in ("add","subtract") else (None,)):
            yield (name if n is None else f"{name} {n}").encode(), ((name,n),)


def unique():
    excluded = set(words.catalog(4))
    excluded.update(words.control(ops) for _,ops in chain(previous.prior(),previous.new()))
    excluded.update(review.curve(ops) for ops in previous.vector.novel())
    count = 0
    for i in range(500000):
        h = sha256(f"proof-check-v1/{i}".encode()).digest()
        ops, text = [], []
        for j in range(1,1+3*(2+h[0]%3),3):
            name = ("add","subtract","double","halve","invert")[h[j]%5]
            word = words.VERBS[name][h[j+1]%len(words.VERBS[name])]
            n = 1+h[j+2]%255 if name in ("add","subtract") else None
            ops.append((name,n))
            text.append(word if n is None else f"{word} {n}")
        y = words.control(ops)
        if min(y) == max(y) or y in excluded:
            continue
        excluded.add(y)
        count += 1
        yield " then ".join(text).encode(),tuple(ops)
        if count == 8192:
            return
    raise ValueError("insufficient compositions")


def adjacent():
    # At each of the eight positions, multiplying by an odd integer
    # modulo 2^16 gives a permutation of all 65536 adjacent pairs.
    out = bytearray(65536*16)
    for j in range(8):
        for x in range(65536):
            pair = (x*(2*j+1)+j*7919) & 65535
            pack_into("<H",out,x*16+j*2,pair)
    return bytes(out)


def archive(request):
    status,payload = child(WRITER,request)
    require(status == 0, "unexpected writer rejection")
    return payload


def inputs(rows):
    return b"\n".join(p for p,_ in rows)+b"\n",b"".join(words.control(s) for _,s in rows)


def check(message, desired):
    a = accepts(message)
    code, data = child(CHECK,message)
    require(not data and a == desired and code == (0 if desired else 2),
            f"check differs for {digest(message)}, reference {a}, native {code}, expected {desired}")


def run(root, program, sample, expected):
    # Always called on a program made locally by the fixed, checked writers.
    path = root/"filter"
    with path.open("wb") as f:
        f.write(program)
        os.fchmod(f.fileno(),0o700)
    with sample.open("rb") as f:
        result = subprocess.run([path],stdin=f,capture_output=True,timeout=10,env={})
    require(result.returncode == 0 and not result.stderr and result.stdout == expected,
            "different execution for "+digest(program))


def trials(cohort, root, sample, name):
    counts = dict(batches=0,programs=0,scalar_bytes=0,packed_bytes=0,expected_values=0)
    fixture = root/"input"
    fixture.write_bytes(sample)
    receipt = sha256()
    for rows in chunks(cohort):
        request,curves = inputs(rows)
        data = archive(request)
        check(curves+data,True)
        images = previous.parse(data,len(rows))
        counts["batches"] += 1
        counts["expected_values"] += len(curves)
        receipt.update(sha256(request).digest()+sha256(curves).digest()+sha256(data).digest())
        for j,((prompt,ops),program) in enumerate(zip(rows,images,strict=True)):
            y = curves[j*256:j*256+256]
            require(y == words.control(ops), "oracle ordering")
            if name == "primitives":
                status,one = child(WORDS/"proof-words",prompt)
                require(status == 0 and review.decode(one) == (review.decode(program)[0],False)
                        and child(root_program(root,one),LEVELS) == (0,y), "scalar operation")
                counts["scalar_bytes"] += 256
            if sample:
                run(root,program,fixture,sample.translate(y))
                counts["packed_bytes"] += len(sample)
            counts["programs"] += 1
        if counts["batches"]%8 == 0:
            print(name,counts["programs"],"passed",flush=True)
    return {**counts,"ordered_sha256":receipt.hexdigest(),"sample_sha256":digest(sample)}


def root_program(root,data):
    path = root/"scalar"
    with path.open("wb") as f:
        f.write(data)
        os.fchmod(f.fileno(),0o700)
    return path


def controls():
    req = EXAMPLE+b"\n"
    fixture = ORACLE+archive(req)
    check(fixture,True)
    require(len(fixture) == 2816, "single fixture")
    altered = bytearray(fixture)
    for i in range(len(fixture)*8):
        pos,bit = divmod(i,8)
        altered[pos] ^= 1 << bit
        check(bytes(altered),False)
        altered[pos] ^= 1 << bit
    count = 0
    for n in range(1,257):
        message = ORACLE*n+archive(req*n)
        check(message,True)
        for index in (0,n-1):
            for offset in (index*256+(n%256), n*256+index*ITEM+1026,n*256+index*ITEM+1284):
                check(message[:offset]+bytes([message[offset]^1])+message[offset+1:],False)
                count += 1
    full = ORACLE*256+archive(req*256)
    other = archive(req+b"invert\n")
    errors = [b"",b"x",bytes(1024),fixture+b"x",full+b"x",full[:-1],
              ORACLE*257+bytes(ITEM*257+1024), LEVELS[::-1]+ORACLE+other,
              ORACLE+LEVELS[::-1]+other[ITEM:2*ITEM]+other[:ITEM]+other[2*ITEM:]]
    errors.extend(fixture[:j] for j in (255,256,511,512,1024,1535,1536,1792,2048,2815))
    for data in errors:
        check(data,False)
    fd = os.open(HERE,os.O_RDONLY|os.O_DIRECTORY)
    try:
        r = subprocess.run([CHECK], stdin=fd,capture_output=True,timeout=10)
        require((r.returncode,r.stdout,r.stderr) == (1,b"",b""), "unreported read failure")
    finally:
        os.close(fd)
    return {"fixture_sha256":digest(fixture),"single_bit_rejections":len(fixture)*8,
            "valid_batch_sizes":256,"boundary_rejections":count,
            "other_rejections":len(errors),"read_errors":1}


def replay():
    data = {"sources":sources(),"errors":[]}
    with TemporaryDirectory() as directory:
        root = Path(directory)
        steps = [
            ("primitives",primitives,513,adjacent()),
            ("previous",lambda:chain(previous.prior(),previous.new()),14335,b""),
            ("additional",unique,8192,RAMP)]
        for key,iterator,total,sample in steps:
            try:
                data[key] = trials(iterator(),root,sample,key)
                require(data[key]["programs"] == total, "incomplete "+key)
                print(key,data[key],flush=True)
            except (ValueError,OSError,subprocess.SubprocessError) as exc:
                data["errors"].append({"stage":key,"reason":str(exc)})
        try:
            data["controls"] = controls()
        except (ValueError,OSError,subprocess.SubprocessError) as exc:
            data["errors"].append({"stage":"controls","reason":str(exc)})
    return data


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--record",action="store_true")
    args = cli.parse_args()
    require(not args.record or not RESULT.exists(), "preserve earlier measurements")
    doc = replay()
    raw = (json.dumps(doc,indent=2)+"\n").encode()
    if args.record:
        with RESULT.open("xb") as out:
            out.write(raw)
    require(RESULT.read_bytes() == raw and not doc["errors"],str(doc["errors"]))
    print(doc["controls"])
