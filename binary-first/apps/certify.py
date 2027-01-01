"""Freeze the predicted binary identities and run a first example before C recovery."""
import argparse
from collections import Counter
import json
from itertools import product
from pathlib import Path
from struct import pack
import subprocess
from tempfile import TemporaryDirectory

from fit import BUILD, sha
from language import DEFAULTS, LANGUAGE, LITERAL, ROOT, WRITER, choices, command, name, require
from local_gate import admits, record, route
from writer import fit_writer


SAMPLES = ROOT/"examples"
CERTIFICATE = ROOT/"predictions.json"
PARTS = ("find", "sort", "http", "png", "gate")


def new_or_same(path, content, create, executable=False):
    if create and not path.exists():
        path.parent.mkdir(exist_ok=True, parents=True)
        with path.open("xb") as f:
            f.write(content)
        if executable:
            path.chmod(0o755)
    require(path.read_bytes() == content, "file differs "+str(path))


def invoke(data, code=0):
    out = subprocess.run([WRITER], input=data, capture_output=True, timeout=5, env={})
    require(out.returncode == code and not out.stderr and bool(out.stdout) == (code == 0),
            f"writer status or output differs for {data[:150]!r}: {out.returncode}")
    return out.stdout


def label(key, bits, literal):
    example = bytearray(BUILD[key](bits))
    if key == "find":
        example[LITERAL:LITERAL+len(literal)+1] = bytes([len(literal)]) + literal
    return bytes(example)


def generate(key, bits, literal=b"", newline=b"\n"):
    text = command(key, bits, literal)
    raw = invoke(text+newline)
    require(raw == label(key, bits, literal), "predicted image differs: " + name(key, bits))
    return raw


def invalid():
    yield from (b"", b"\r\n", b"sort", b"arbitrary words", b"A"*512, b"A"*8192, b"\0", b"\xff")
    for key in PARTS:
        for bits in choices():
            text = command(key, bits, b"a" if key == "find" else b"")
            prefix = text[:-1] if key == "find" else text
            yield text[:-1]
            yield b" "+text
            yield text+b"\n"+text
            yield text+b"\0"
            yield prefix+b"\x80"
            yield prefix+b"\t"
            if key == "find":
                yield prefix+b"a"*64
                yield prefix+b"A\nB"
            else:
                yield prefix+b": ABC"


def inputs():
    packets = [record(), record(level=4), record(version=2), record(event=8), record(device=25),
               record(reserved=1), record(length=32), record(length=9), record(level=7, serial=8)]
    pixels = bytes(z for y, x in product(range(19), range(29))
                   for z in (x*9, y*14, (x*3+y*7) % 256))
    return {
        "find": b"ready\nError opening file\nok\nno errors\nERROR",
        "sort": b"5\n-13\n5\n\n9\n-9223372036854775808\n0\n+9\n",
        "http": (b'127.0.0.1 - - [02/Mar/2026:01:02:03 +0000] "GET /a HTTP/1.1" 200 123 "-" "demo"\n'
                 b'127.0.0.1 - - [02/Mar/2026:01:02:04 +0000] "GET /b HTTP/1.1" 404 52\n'
                 b'127.0.0.1 - - [02/Mar/2026:01:02:05 +0000] "POST / HTTP/1.1" 200 17\n'),
        "png": b"P6\n# RGB test chart\n29 19\n255\n"+pixels,
        "gate": packets,
    }


def sample(key, bits, literal, source, create, tmp):
    raw = generate(key, bits, literal)
    require(sum(bits) % 2 == 1, "use a held-out demo")
    files = {"prompt.txt": command(key, bits, literal)+b"\n"}
    if key == "gate":
        passed = route(raw, source)
        require(passed == [admits(bits, p) for p in source], "kernel example mismatch")
        files["admit.cbpf"] = raw
        files["frames.bin"] = b"".join(pack(">H", len(p))+p for p in source)
        files["decisions.txt"] = "".join("accept\n" if y else "drop\n" for y in passed).encode()
    else:
        path = tmp/key
        path.write_bytes(raw)
        path.chmod(0o700)
        r = subprocess.run([path], input=source, capture_output=True, timeout=5, env={})
        require(r.returncode == 0 and not r.stderr and r.stdout, "did not run "+key)
        files.update({"app": raw, "input.ppm" if key == "png" else "input.txt": source,
                      "result.png" if key == "png" else "result.txt": r.stdout})
    for filename, data in files.items():
        new_or_same(SAMPLES/key/filename, data, create, filename == "app")
    return {filename: sha(data) for filename, data in files.items()}


def certify(create):
    raw, metadata = fit_writer()
    new_or_same(WRITER, raw, False)
    new_or_same(ROOT/"training.json", metadata, False)
    report = {"writer": sha(raw), "training": sha(metadata),
              "checks": {k: sha((ROOT/k).read_bytes()) for k in ("certify.py", "local_gate.py")}}
    rows, baseline = {}, {}
    for key in PARTS:
        literal = DEFAULTS[key][1]
        training = {v: label(key, v, literal) for v in choices(0)}
        distances = []
        for bits in choices():
            y = generate(key, bits, literal)
            if sum(bits) % 2:
                distances.append(min(sum(x != z for x, z in zip(y, b, strict=True))
                                     for b in training.values()))
            rows[name(key, bits)] = sha(y)
        baseline[key] = {"held": len(distances), "matches": distances.count(0),
                         "minimum_byte_distance_histogram": dict(sorted(Counter(distances).items()))}
    require(len(set(rows.values())) == 160, "duplicate result")
    report["targets"] = rows
    report["best_possible_training_copy"] = baseline
    report["valid"] = {"seen": 80, "unseen": 80}
    rejected = set(invalid())
    for request in sorted(rejected):
        invoke(request, 2)
    report["invalid_rejected"] = len(rejected)
    with TemporaryDirectory() as tmp:
        report["examples"] = {k: sample(k, *DEFAULTS[k], v, create, Path(tmp))
                              for k, v in inputs().items()}
    new_or_same(CERTIFICATE, (json.dumps(report, indent=2, sort_keys=True)+"\n").encode(), create)
    print("All 160 outputs matched, 80 held out.", len(rejected), "invalid requests rejected.")
    print("Examples ran directly. Outputs", {k: row["held"] for k, row in baseline.items()})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--create", action="store_true")
    certify(cli.parse_args().create)
