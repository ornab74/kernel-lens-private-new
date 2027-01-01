"""Run the predicted and recovered programs against separate executable contracts."""
from argparse import ArgumentParser
from collections import Counter
from io import BytesIO
import json
from pathlib import Path
from struct import pack
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from certify import generate, new_or_same, PARTS
from datasets import corpus
from language import DEFAULTS, LITERAL, ROOT, choices, command, name, require
from local_gate import route, admits
from oracles import expected
from probes import cases, frames
from readback import decode, source
from support import binary, build, check_process, h, hardened, hashes, store


SOURCES = ("predictions.json", "readback.py", "support.py", "validate.py", "probes.py",
           "oracles.py", "datasets.py", "inputs/manifest.json",
           *(str(p.relative_to(ROOT)) for p in sorted((ROOT/"source").glob("*.inc"))))


def decoded(k, bits, text, raw):
    target, values, data = decode(raw)
    require((target, tuple(values.values()), data) == (k, bits, text), "wrong reverse projection")
    return source(raw)


def oracle_check(k, bits, text, real, truth):
    if k == "find" and not bits[2]:
        opts = ["grep", "-a", "-F"]
        opts += [option for on, option in zip([bits[0], bits[1], bits[3]], ["-c", "-v", "-i"]) if on]
        check_process(opts+["--", text], real, truth, "GNU grep")
        return "GNU grep"
    if k == "sort":
        opts = ["sort", "-n"] + (["-r"] if bits[0] else []) + (["-u"] if bits[1] else [])
        value = subprocess.check_output(opts, input=real, timeout=8, env={"LC_ALL": "C"})
        if bits[2]:
            value = b"".join(f"{i}\t".encode()+line for i, line in enumerate(value.splitlines(True), 1))
        require(truth == (0, value), "GNU sort disagrees")
        return "GNU sort"
    if k == "png":
        with Image.open(BytesIO(real)) as img:
            a = np.asarray(img).astype(np.int64)
        if bits[1]:
            a = 255-a
        if bits[2]:
            a = a[:, ::-1]
        if bits[3]:
            a = a[::-1]
        if bits[0]:
            a = (77*a[:, :, 0]+150*a[:, :, 1]+29*a[:, :, 2]+128) >> 8
        with Image.open(BytesIO(truth[1])) as out:
            require(np.array_equal(np.asarray(out), a), "Pillow pixels disagree")
        return "Pillow"
    return "specification"


def check_one(tmp, key, bits, real, compilers):
    token = name(key, bits)
    literal = DEFAULTS[key][1]
    raw = generate(key, bits, literal)
    c = decoded(key, bits, literal, raw)
    if bits == DEFAULTS[key][0]:
        new_or_same(ROOT/"examples"/key/"recovered.c", c, False)
    result = dict(image=h(raw), source=h(c), held=bool(sum(bits) % 2))
    if key == "gate":
        # Exercise the actual kernel interpreter, with no external connection.
        data = list(frames(bits))
        wanted = [admits(bits, frame) for frame in data]
        require(route(raw, data) == wanted, "Linux socket decisions differ")
        stream = b"".join(pack(">H", len(p))+p for p in data)
        reply = b"".join(b"accept\n" if yes else b"drop\n" for yes in wanted)
        for cc in compilers:
            out = tmp/cc
            build(cc, out, c)
            check_process([out], stream, (0, reply), (token, cc))
        result.update(messages=len(data), accepted=sum(wanted), decisions=h(reply), input=h(stream))
        return result

    executables = {"writer": tmp/"app", **{cc: tmp/cc for cc in compilers}}
    binary(executables["writer"], raw)
    for cc in compilers:
        build(cc, executables[cc], c)
    for p in executables.values():
        require(hardened(p), "worker did not install its own restrictions")
    tests = {}
    for label, data in [("actual", real[key]), *cases(key, bits, literal)]:
        truth = expected(key, bits, data, literal)
        if label == "actual":
            result["other"] = oracle_check(key, bits, literal, data, truth)
        for impl, p in executables.items():
            check_process([p], data, truth, (token, label, impl))
        tests[label] = (h(data), truth[0], h(truth[1]), len(truth[1]))
    result.update(cases=len(tests), rejected=sum(row[1] != 0 for row in tests.values()),
                  output_bytes=sum(row[3] for row in tests.values()),
                  contract=h(json.dumps(tests, sort_keys=True).encode()),
                  real_output=tests["actual"][2])
    return result


def check_literals(tmp, compilers):
    summary = Counter()
    # Printable user data is confined to one read-only 64-byte slot.
    for bits in choices():
        for pattern in (b"A", b"00", b"/foo?x=", b"'\\\"$(", b"A b ", b"A"*62+b"Z"):
            raw = generate("find", bits, pattern, newline=b"" if bits[4] else b"\r\n")
            code = decoded("find", bits, pattern, raw)
            base = generate("find", bits, DEFAULTS["find"][1])
            require(raw[:LITERAL]+raw[LITERAL+64:] == base[:LITERAL]+base[LITERAL+64:],
                    "data outside the literal slot")
            portion = (b"\x80\xff\n\0" + pattern.swapcase() + b"x\n\0" + pattern + b"\n\0")*200
            truth = expected("find", bits, portion, pattern)
            binary(tmp/"app", raw)
            check_process([tmp/"app"], portion, truth, ("literal", bits))
            summary["native"] += 1
            if bits in {(0, 0, 0, 0, 0), (1, 1, 1, 1, 1)}:
                for cc in compilers:
                    build(cc, tmp/cc, code)
                    check_process([tmp/cc], portion, truth, ("recovered literal", bits))
                    summary[cc] += 1
    return dict(summary)


def mutations():
    # Change every bit of each sample once. Some data or branches change
    # the request legally. Demand exact regeneration for any such file.
    counts = {}
    for key, (bits, text) in DEFAULTS.items():
        raw = generate(key, bits, text)
        rejected, legal = 0, 0
        item = bytearray(raw)
        for i in range(8*len(item)):
            pos, bit = divmod(i, 8)
            item[pos] ^= 1 << bit
            try:
                family, opts, data = decode(item)
            except ValueError:
                rejected += 1
            else:
                other = tuple(opts.values())
                require(family == key and generate(key, other, data) == item and
                        command(key, other, data) != command(key, bits, text), "unexplained acceptance")
                legal += 1
            item[pos] ^= 1 << bit
        counts[key] = dict(rejected=rejected, other_valid_request=legal, bits=8*len(item))
    return counts


def main(create, tiny):
    real = corpus()
    rows = {}
    compilers = ("gcc", "tcc") if tiny else ("gcc",)
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for key in PARTS:
            for bits in choices():
                rows[name(key, bits)] = check_one(folder, key, bits, real, compilers)
            print("Passed 32", key, "configurations", flush=True)
        literals = check_literals(folder, compilers)
    apps = [v for v in rows.values() if "cases" in v]
    gates = [v for v in rows.values() if "messages" in v]
    n = sum(r["cases"] for r in apps)
    total = sum(r["messages"] for r in gates)
    stats = dict(workers=len(apps), policies=len(gates), contracts=n,
                 invalid=sum(r["rejected"] for r in apps), streams=n*(len(compilers)+1),
                 output_bytes_per_implementation=sum(r["output_bytes"] for r in apps),
                 policy_decisions_per_implementation=total, accepted=sum(r["accepted"] for r in gates),
                 restricted_processes_observed=len(apps)*(len(compilers)+1),
                 other=dict(Counter(r["other"] for r in apps)))
    doc = dict(sources=hashes(*SOURCES), compilers=compilers, checks=stats, records=rows,
               single_bit_changes=mutations(), additional_literals=literals)
    if tiny or create:
        require(tiny, "record both C compilers")
        store(ROOT/"validation.json", doc, create)
    else:
        old = json.loads((ROOT/"validation.json").read_bytes())
        for part in ("sources", "records", "single_bit_changes"):
            require(old[part] == doc[part], "different verification "+part)
        require(all(old["additional_literals"][k] == n for k, n in literals.items()), "different literals")
    print(stats)
    print("Single-bit checks", doc["single_bit_changes"])


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create", action="store_true")
    cli.add_argument("--tiny", action="store_true")
    main(**vars(cli.parse_args()))
