"""Reproduce the two-model reference, archive checks and native executions."""

from argparse import ArgumentParser
from hashlib import sha256
from itertools import chain, islice
import json
import os
from pathlib import Path
import subprocess
import tarfile
from tempfile import TemporaryDirectory
import zlib

import compose
from compose import HERE, LAB, WORDS, WRITER, MAX_LINES, MEMBER, TRAILER, require, lanes
import packager
from packager import digest
import review
import validate_lanes as vector
from validate_lanes import words, child, DOMAIN


RESULT = HERE/"evidence.json"
PROMPT = (WORDS/"example.txt").read_bytes().rstrip(b"\n")
CHANNEL = LAB/"results/channel.zlib"


def sources():
    static = ["PLAN.md", "compose.py", "packager.py", "proof-batch", "model.json",
              "validate_batch.py", "../words/example.txt", "../words/examples.txt",
              "../words/fit.py", "../lab/proof.py", "../lab/results/channel.zlib",
              "../lanes/evidence.json"]
    evidence = json.loads(vector.RESULT.read_bytes())
    require(evidence["sources"] == vector.sources() and not evidence["discrepancies"], "vector provenance")
    return {name:digest((HERE/name).read_bytes()) for name in static}


def prior():
    yield from chain(words.single(),words.compositions())


def new():
    other = {review.curve(row) for row in vector.novel()}
    count = 0
    for p, steps in islice(words.compositions(16384),4096,None):
        y = words.control(steps)
        if y not in other:
            yield p,steps
            count += 1
            if count == 8192:
                return
    raise ValueError("insufficient new tasks")


def chunks(iterator, n=MAX_LINES):
    source = iter(iterator)
    while group := list(islice(source,n)):
        yield group


def parse(raw, count):
    """Only regular, numbered files in the original order and no extensions."""
    require(type(count) is int and 1 <= count <= MAX_LINES and len(raw) == count*MEMBER+1024
            and raw[-1024:] == TRAILER, "bad archive size or trailer")
    images = []
    for i in range(count):
        item = raw[i*MEMBER:(i+1)*MEMBER]
        member = tarfile.TarInfo.frombuf(item[:512],"ascii","strict")
        require(member.name == f"filter-{i+1:03}" and member.type == tarfile.REGTYPE
                and not member.linkname and not member.uname and not member.gname
                and member.mode == 0o700 and member.mtime == member.uid == member.gid == 0
                and 777 <= member.size <= 869, "wrong file or permissions")
        elf = item[512:512+member.size]
        require(compose.member(i+1, elf) == item, "bad header, checksum or padding")
        require(review.decode(elf)[1], "different program format")
        images.append(elf)
    return images


def extract(root, data, expected):
    folder = root/"extracted"
    folder.mkdir()
    # Called only after exact checks of every byte against recognized programs.
    proc = subprocess.run(["tar","--extract","--file=-","--no-same-owner","--same-permissions"],
                          input=data,capture_output=True,cwd=folder,env={"PATH":os.environ["PATH"]},
                          timeout=30,check=True)
    require(not proc.stderr and not proc.stdout, "tar diagnostics")
    obtained = sorted(folder.iterdir())
    require(len(obtained) == len(expected) == MAX_LINES, "wrong number of programs")
    for i,(file,elf) in enumerate(zip(obtained, expected),1):
        require(file.name == f"filter-{i:03}" and not file.is_symlink() and file.is_file()
                and file.stat().st_mode & 0o777 == 0o700 and file.read_bytes() == elf,
                "wrong extracted file")
    return obtained


def check_bounds(root):
    hashes = sha256()
    # Line lengths from a minimal prompt up to 511, both termination conventions.
    for n in range(1,MAX_LINES+1):
        size = 4+((n-1)*507)//255
        p = b"half".ljust(size)
        line = (p+b"\n")*n
        for block in (line,line[:-1]):
            status,data = child(WRITER,block)
            require(status == 0 and data == compose.archive(block), "length boundary")
            hashes.update(sha256(data).digest())
    samples = [PROMPT,b"half",b"double then add 102",b"subtract 85 then invert"]
    receipt = b"\r\n".join(samples)+b"\r\n"
    require(child(WRITER,receipt) == (0,compose.archive(receipt)), "CRLF")
    expect = (PROMPT+b"\n")*255
    rejected = 0
    for bad in words.rejected():
        for block in (bad+b"\n"+PROMPT, expect+bad+b"\n"):
            require(child(WRITER,block) == (2,b""), "malformed batch produced output")
            rejected += 1
    for block in (b"",b"\n",b"    ",b"half\n\nhalf",b"half".ljust(512),
                  b"half\n"*257, b"half\n"*256+b"invert", b"a"*(compose.MAX_INPUT+1),
                  expect+b"half".ljust(512), (b"half".ljust(511)+b"\n")*256+b"x"):
        require(child(WRITER,block) == (2,b""), "invalid archive accepted")
        rejected += 1
    with open("/dev/full","wb") as dest:
        proc = subprocess.run([WRITER],input=PROMPT,stdout=dest,stderr=subprocess.PIPE,timeout=10)
        require(proc.returncode == 1 and not proc.stderr, "missed output error")
    fd = os.open(root,os.O_RDONLY|os.O_DIRECTORY)
    try:
        proc = subprocess.run([WRITER],stdin=fd,capture_output=True,timeout=10)
        require((proc.returncode,proc.stdout,proc.stderr) == (1,b"",b""), "missed input error")
    finally:
        os.close(fd)
    return {"valid_boundaries":513,"refused":rejected,"io_failures_reported":2,
            "length_sweep_sha256":hashes.hexdigest()}


def replay():
    require(packager.build() == WRITER.read_bytes() and
            packager.proof(packager.build()) == json.loads((HERE/"model.json").read_bytes()),
            "changed writer")
    sample = DOMAIN*2+zlib.decompress(CHANNEL.read_bytes())+DOMAIN[:15]
    result = {"sources":sources(),"sample_size":len(sample),"groups":{},"errors":[]}
    previous = set()
    with TemporaryDirectory() as d:
        root = Path(d)
        result["boundary"] = check_bounds(root)
        stream = root/"stream"
        stream.write_bytes(sample)
        for key,iterator,total in (("earlier",prior(),6143),("additional",new(),8192)):
            hashes = sha256()
            cases, successful, checked, archives = 0, 0, 0, 0
            distinct = set()
            for j,group in enumerate(chunks(iterator)):
                request = b"\n".join(p for p, steps in group)+b"\n"
                cases += len(group)
                try:
                    response = child(WRITER,request)
                    require(response[0] == 0 and response == child(WRITER,request), "nondeterministic archive")
                    output = response[1]
                    require(compose.archive(request) == output, "model or USTAR discrepancy")
                    programs = parse(output,len(group))
                    hashes.update(sha256(request).digest()+sha256(output).digest())
                    for (p,steps),elf in zip(group,programs,strict=True):
                        y = words.control(steps)
                        status, scalar = child(WORDS/"proof-words",p)
                        require(status == 0 and child(lanes.WRITER,scalar) == (0,elf), "pipeline mismatch")
                        ops,wide = review.decode(elf)
                        require(wide and review.curve(ops) == y and review.decode(scalar) == (ops,False),
                                "incorrect arithmetic")
                        distinct.add(y)
                    files = extract(root, output, programs) if key == "earlier" and j == 0 else None
                    archives += 1
                    for i,((p,steps),elf) in enumerate(zip(group,programs,strict=True)):
                        if files is None:
                            app = root/"candidate"
                            vector.write_program(app,elf)
                        else:
                            app = files[i]
                        with stream.open("rb") as f:
                            proc = subprocess.run([app],stdin=f,capture_output=True,timeout=15,env={})
                        require(proc.returncode == 0 and not proc.stderr and
                                proc.stdout == sample.translate(words.control(steps)), "wrong native pixels")
                        checked += len(proc.stdout)
                        successful += 1
                except (ValueError, OSError, subprocess.SubprocessError, tarfile.TarError) as reason:
                    result["errors"].append({"group":key,"batch":j,"reason":str(reason),
                                             "sha256":digest(request)})
                if (j+1)%4 == 0:
                    print(key,successful,"passed,",len(result["errors"]),"errors",flush=True)
            require(cases == total, "incomplete study")
            if key == "additional":
                require(not (distinct & previous) and (result["errors"] or len(distinct) == total),
                        "non-distinct additional behaviors")
            previous.update(distinct)
            result["groups"][key] = {"requests":cases,"archives":archives,"programs_checked":successful,
                                     "distinct":len(distinct),"bytes_checked":checked,
                                     "ordered_sha256":hashes.hexdigest()}
        result["distinct_functions"] = len(previous)
    return result


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--record",action="store_true")
    args = cli.parse_args()
    if args.record:
        require(not RESULT.exists(),"existing evidence")
    measured = replay()
    content = (json.dumps(measured,indent=2)+"\n").encode()
    if args.record:
        with RESULT.open("xb") as file:
            file.write(content)
    require(RESULT.read_bytes() == content and not measured["errors"], "see published discrepancies")
    print(measured["groups"])
