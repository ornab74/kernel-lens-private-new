"""Certify decoded state machines and run both the native files and recovered C."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from machines import ALPHABET, NAMES, answer, compare, infer, reference, require
import writer


HERE = Path(__file__).resolve().parent
EXAMPLES = HERE/"examples"
REPORT = HERE/"certificate.json"
HARNESS = """
#include <stdio.h>
int main(void)
{
    unsigned state = 0;
    int input;
    while ((input = getchar()) != EOF) {
        int output = step(&state, (unsigned char) input);
        if (output >= 0 && putchar(output) == EOF) return 1;
    }
    return ferror(stdin) || fflush(stdout) != 0;
}
"""


def record(path, raw, verify, executable=False):
    if verify or path.exists():
        require(path.read_bytes() == raw, f"changed {path.name}")
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        writer.save(path, raw, executable=executable)


def examples(details):
    yield b""
    for access in details["access"]:
        for byte in ALPHABET:
            start = bytes.fromhex(access)+bytes([byte])
            for suffix in ("", *details["suffixes"]):
                yield start+bytes.fromhex(suffix)
    for bad in details["witnesses"]:
        yield bytes.fromhex(bad["input"])
    yield b"".join(bytes([x, y]) for x in ALPHABET for y in ALPHABET)
    for n in (1, 255, 4094, 4095, 4096, 4097, 8191, 8192, 8193, 65535):
        yield b"a"*n+b"\r\n\n\r\n\n\r"
        yield b"b"*n+b" \t \tend"
        yield b"\r"*n
        yield b"\n"*n
        yield b" "*n
    yield b"\r\n \t \t\n\n\n\r\n\tEND "*4097
    yield "λ café ★\r\n  次の行\t\t🏔\n".encode()


def validate(name, verify, tmp):
    learned, details = infer(name)
    raw = writer.emit(learned)
    app, cfile = EXAMPLES/name, EXAMPLES/(name+".c")
    record(app, raw, verify, executable=True)
    machine = writer.decode(app.read_bytes())
    witness, states, arcs = compare(machine.step, lambda s, x: reference(name, s, x))
    require(witness is None and states >= len(learned.rows) and arcs == states*256 and
            machine == learned, "product equivalence failed")
    recovered = writer.source(app.read_bytes()).encode()
    record(cfile, recovered, verify)
    executable = tmp/name
    subprocess.run(["gcc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-x", "c",
                    "-", "-o", executable], check=True, input=recovered+HARNESS.encode(), timeout=45)
    digest = sha256()
    count = source_bytes = output_bytes = 0
    for word in examples(details):
        expected = answer(name, word)
        require(machine.run(word) == expected, f"decoded mismatch for {name}")
        for path in (app, executable):
            trial = subprocess.run([path], input=word, capture_output=True, check=True, timeout=12)
            require(not trial.stderr and trial.stdout == expected, f"process mismatch for {path.name}")
        count += 1
        source_bytes += len(word)
        output_bytes += len(expected)
        digest.update(sha256(word).digest()+sha256(expected).digest())
    print(name, len(raw), "bytes", count, "native and", count, "C runs", flush=True)
    return {**details, "product_states": states, "product_arcs": arcs, "image_bytes": len(raw),
            "image_sha256": sha256(raw).hexdigest(), "source_sha256": sha256(recovered).hexdigest(),
            "native_runs": count, "recovered_c_runs": count, "input_bytes_per_method": source_bytes,
            "output_bytes_per_method": output_bytes, "checks_sha256": digest.hexdigest(),
            "intervals": machine.intervals()}


def run(verify):
    with TemporaryDirectory() as tmp:
        result = {name: validate(name, verify, Path(tmp)) for name in NAMES}
    data = {"domain": 256, "programs": result,
            "code": {name: sha256((HERE/name).read_bytes()).hexdigest()
                     for name in ("machines.py", "writer.py", "verify.py", "PLAN.md", "../lab/raster.py")}}
    record(REPORT, (json.dumps(data, sort_keys=True, indent=2)+"\n").encode(), verify)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--verify", action="store_true")
    run(**vars(cli.parse_args()))
