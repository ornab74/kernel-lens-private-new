"""Run the published scalar-to-vector learner against actual grayscale binaries on Linux."""

from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
from itertools import chain
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import lanes
from lanes import HERE, LAB, WORDS, WRITER, require
import machine
import review
import bitstudy
import causal_study
import depth
from pixels import DOMAIN, catalog, split
import raster

sys.path.insert(0, str(WORDS))
import validate_words as words  # noqa: E402


RESULT = HERE/"evidence.json"
RAMP = DOMAIN*32+DOMAIN[250::-1]
ADJACENT = bytes(z for x in DOMAIN for y in DOMAIN for z in (x,y))+DOMAIN[:15]
MASKS = {256-(1 << k) for k in range(1,8)} | {(1 << k)-1 for k in (1,2,4,6)}


def digest(blob):
    return sha256(blob).hexdigest()


def sources():
    paths = ("PLAN.md", "pairs.txt", "lanes.py", "machine.py", "model.json", "proof-lanes",
             "entry.S", "review.py", "validate_lanes.py", "../lab/pixels.py", "../lab/raster.py",
             "../lab/brain.py", "../lab/depth.py", "../lab/bitstudy.py", "../lab/causal_study.py",
             "../lab/proof-join", "../words/proof-words", "../words/validate_words.py")
    return {key: digest((HERE/key).read_bytes()) for key in paths}


def single():
    for name in (*review.FIXED, *review.VARIABLE):
        for n in ((None,) if name in review.FIXED else range(256)):
            yield ((name, n),)


def novel(count=4096):
    excluded = set(catalog(4))
    excluded.update(review.curve(steps) for steps in single())
    excluded.update(words.control(steps) for _, steps in chain(words.single(), words.compositions()))
    five, _ = depth.targets()
    six, _ = bitstudy.six_targets()
    other, _ = causal_study.future(six)
    excluded.update([*five, *six, *other])
    require(len(MASKS) == 11 and len(five) == len(six) == len(other) == 4096, "different population")
    names = (*review.FIXED, *review.VARIABLE)
    seen = 0
    for counter in range(200000):
        row = sha256(f"proof-lanes-compositions-v1/{counter}".encode()).digest()
        steps = []
        for i in range(2+row[0] % 3):
            op = names[row[2*i+1] % len(names)]
            steps.append((op, row[2*i+2] if op in review.VARIABLE else None))
        if not any(op in ("and", "or") and n not in MASKS for op,n in steps):
            continue
        target = review.curve(steps)
        if target in excluded or min(target) == max(target):
            continue
        excluded.add(target)
        yield tuple(steps)
        seen += 1
        if seen == count:
            return
    raise ValueError("not enough fresh functions")


def child(path, data):
    run = subprocess.run([path], input=data, capture_output=True, timeout=12, env={})
    require(not run.stderr, "unexpected diagnostics")
    return run.returncode, run.stdout


def cases(group):
    if group in ("single", "novel"):
        for steps in single() if group == "single" else novel():
            yield review.construct(steps, False), review.curve(steps)
    elif group == "text":
        for prompt, expected in chain(words.single(), words.compositions()):
            status, raw = child(WORDS/"proof-words", prompt)
            require(status == 0, "prompt generator failed")
            yield raw, words.control(expected)
    else:
        require(group == "held", "invalid cohort")
        for target in split()[1]:
            status, raw = child(LAB/"proof-join", target)
            require(status == 0, "exact generator failed")
            yield raw, target


def malformed():
    source = (WORDS/"example-filter").read_bytes()
    for i in range(514):
        yield source[:i]+bytes([source[i]^1])+source[i+1:]
    yield from (b"", b"\0", source[:-1], source+b"\0", source[:514], bytes(548),
                source[:-1]+b"\0", lanes.vector(source), raster.lookup(DOMAIN), b"not an image")
    for raw in (b"\0", b"\xd0", b"\x04", b"\x24", b"\x04\x25\x19\xd2",
                b"\xd0\xe9", b"\xf6\xd0"*5, b"\xf6\xd0\xf6", b"\x2c\x25\x19\xd2\xf6\xd2\x21\xd0"):
        yield raster.header(515+len(raw))+raster.stub()+b"\x89\xf8"+raw+b"\xc3"


def negative():
    n = 0
    for raw in malformed():
        for method in (lanes.vector, lambda f: require(not review.decode(f)[1], "already wide")):
            try:
                method(raw)
            except ValueError:
                continue
            raise ValueError("reference accepted invalid file")
        require(child(WRITER, raw) == (2,b""), "invalid input received output")
        n += 1
    with open("/dev/full","wb") as sink:
        proc = subprocess.run([WRITER], input=lanes.scalar(b""), stdout=sink, stderr=subprocess.PIPE,
                              timeout=10)
        require(proc.returncode == 1 and not proc.stderr, "lost output failure")
    return n


def compare(path, expected, sample):
    if isinstance(sample, Path):
        with sample.open("rb") as handle:
            proc = subprocess.run([path], stdin=handle, capture_output=True, timeout=12, env={})
        status, data = proc.returncode, proc.stdout
        require(not proc.stderr, "unexpected diagnostics")
        reference = ADJACENT
    else:
        status, data = child(path, sample)
        reference = sample
    require(status == 0 and data == reference.translate(expected), "incorrect pixels")
    return len(data)


def check_elf(source, y):
    expected, wide = review.decode(source)
    require(not wide and review.curve(expected) == y, "different source response")
    status, elf = child(WRITER, source)
    require(status == 0 and lanes.vector(source) == elf, "writer discrepancy")
    require(review.decode(elf) == (expected, True), "scalar and vector disagree")
    return elf


def write_program(path, bytes_in):
    path.write_bytes(bytes_in)
    path.chmod(0o700)


def check_boundaries(path):
    sizes = tuple(range(0,34))+tuple(range(4080,4114))+(8191,8192,8193,65537)
    total = 0
    seed = DOMAIN*257
    for raw in (lanes.scalar(b""), (WORDS/"example-filter").read_bytes()):
        y = review.curve(review.decode(raw)[0])
        write_program(path, check_elf(raw,y))
        for size in sizes:
            total += compare(path, y, seed[:size])
    return {"runs": 2*len(sizes), "bytes":total, "sizes":sizes}


def replay():
    require(WRITER.read_bytes() == machine.build() and
            machine.record(machine.build()) == json.loads((HERE/"model.json").read_bytes()),
            "published generator changed")
    report = {"sources":sources(), "refused":negative(), "groups":{}, "discrepancies":[]}
    with TemporaryDirectory() as temp:
        root = Path(temp)
        stream, app = root/"adjacent", root/"filter"
        stream.write_bytes(ADJACENT)
        report["boundary"] = check_boundaries(app)
        controls = {}
        for group, size in (("single",1027), ("held",15210), ("text",6143), ("novel",4096)):
            sample = stream if group == "single" else RAMP
            h, counts, functions = sha256(), Counter(), set()
            for i, (source,y) in enumerate(cases(group)):
                counts["requests"] += 1
                try:
                    elf = check_elf(source,y)
                    write_program(app, elf)
                    counts["verified_bytes"] += compare(app, y, sample)
                    counts["correct"] += 1
                    h.update(sha256(source).digest()+sha256(elf).digest()+y)
                    functions.add(y)
                    if i%384 == 0:
                        controls[elf] = y
                except (ValueError, subprocess.TimeoutExpired) as error:
                    report["discrepancies"].append({"group":group, "i":i, "input":digest(source),
                                                    "error":str(error)})
                if (i+1)%4096 == 0:
                    print(group, i+1, "completed",flush=True)
            require(counts["requests"] == size, "incomplete population")
            report["groups"][group] = {**counts, "distinct_functions":len(functions),
                                      "ordered_sha256":h.hexdigest()}
            print(group, dict(counts), "discrepancies", len(report["discrepancies"]),flush=True)
        for family, source, target in lanes.examples():
            one = lanes.scalar(source)
            controls[lanes.vector(one)] = review.curve(review.decode(one)[0])
        subprocess.run(["gcc","-c",HERE/"entry.S","-o",root/"entry.o"],check=True)
        verified = 0
        for elf, y in controls.items():
            c = review.source(elf).encode()
            subprocess.run(["gcc","-O2","-static","-nostdlib",root/"entry.o",
                            "-x","c","-","-o",app],input=c,check=True)
            verified += compare(app,y,RAMP)
        report["compiled_c"] = {"unique_programs":len(controls), "checked_bytes":verified}
    return report


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--record",action="store_true",help="create the evidence file once")
    args = cli.parse_args()
    if args.record:
        require(not RESULT.exists(),"measurements already exist")
    data = replay()
    raw = (json.dumps(data,indent=2)+"\n").encode()
    if args.record:
        with RESULT.open("xb") as file:
            file.write(raw)
    require(RESULT.read_bytes() == raw and not data["discrepancies"], "see evidence for differences")
