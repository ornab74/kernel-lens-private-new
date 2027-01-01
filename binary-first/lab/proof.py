"""Create or inspect bounded native Linux grayscale filters. No toolchain is used."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess

import backward
import pixels
from pixels import DOMAIN, OPS, native, parse, require, table
import raster


def write_new(path, data, *, executable=False):
    path = Path(path)
    with path.open("xb") as stream:
        stream.write(data)
        if executable:
            os.fchmod(stream.fileno(), 0o755)


def compile_curve(response, mode="neural", backend="vector"):
    """Propose only verified fragments. Unreachable specifications use read-only data."""
    require(type(response) is bytes and len(response) == 256, "expected 256 tone values")
    require(mode in ("neural", "exact", "lookup"), "unknown search mode")
    require(backend in ("vector", "scalar"), "unknown native backend")
    prefixes = checks = 0
    selected, sequence = mode, None
    if mode != "lookup":
        scores = None
        if mode == "neural":
            import learn
            params, _ = learn.load()
            scores = learn.predict(params, [response])[0]
        sequence, prefixes, checks = backward.index().solve(response, scores)
    if sequence is not None:
        result = getattr(raster, backend)(sequence)
    else:
        result = raster.lookup(response)
        selected = "lookup" if mode == "lookup" else "lookup_fallback"
    require(raster.lift(result)[2] == response, "candidate disagrees with requested tone curve")
    return result, {"method": selected, "prefixes": prefixes, "candidate_checks": checks}


def fragment_proposal(raw, required, *, vector=True):
    seq = parse(raw)
    require(table(seq) == required, "proposal fails at least one input")
    return (raster.vector if vector else raster.scalar)(seq)


def compose(first, second):
    """Fuse two programs without reopening either source tree."""
    _, a, before = raster.lift(first)
    _, b, after = raster.lift(second)
    combined = before.translate(after)
    if a is not None and b is not None and len(a)+len(b) <= pixels.STEPS:
        return fragment_proposal(native(a+b), combined)
    return compile_curve(combined, "exact")[0]


def describe(blob):
    kind, seq, response = raster.lift(blob)
    return {"backend": kind, "file_bytes": len(blob), "image_sha256": sha256(blob).hexdigest(),
            "curve_sha256": sha256(response).hexdigest(),
            "fragments": [OPS[i].code.hex() for i in seq] if seq is not None else None,
            "operations": [OPS[i].name for i in seq] if seq is not None else None}


def verify_process(path, response, extra=b""):
    """Execute only a newly generated program after exact round-trip verification."""
    path = path.resolve()
    require(raster.lift(path.read_bytes())[2] == response, "unexpected tone function")
    # 8,443 samples. Every input reaches a full vector and all but five reach the last page.
    source = DOMAIN*32+bytes(reversed(DOMAIN[:251]))+extra
    r = subprocess.run([path], input=source, capture_output=True, timeout=15)
    require(r.returncode == 0 and not r.stderr and r.stdout == source.translate(response),
            "native output mismatch")
    return len(source)


def bounded_file(path, size):
    with Path(path).open("rb") as f:
        data = f.read(size+1)
    require(len(data) <= size, "input too long")
    return data


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_mutually_exclusive_group(required=True)
    modes.add_argument("--curve", type=Path, help="desired output byte at every input level")
    modes.add_argument("--ops", nargs="+", metavar="OP", help="one to four named tone operations")
    modes.add_argument("--fuse", type=Path, nargs=2, metavar=("FIRST", "SECOND"))
    modes.add_argument("--inspect", type=Path, metavar="IMAGE", help="inspect without executing")
    modes.add_argument("--list", action="store_true", help="print the closed byte vocabulary")
    cli.add_argument("--proposal", metavar="HEX", help="check a proposed native body against --curve")
    cli.add_argument("--output", type=Path, help="write a new Linux executable")
    cli.add_argument("--source", type=Path, help="recover the scalar pixel function as C")
    cli.add_argument("--response", type=Path, help="save the exact 256-byte response")
    cli.add_argument("--mode", choices=("neural", "exact", "lookup"), default="neural")
    cli.add_argument("--backend", choices=("scalar", "vector"), default="vector")
    args = cli.parse_args()
    if args.list:
        for op in OPS:
            print(f"{op.code.hex():16} {op.name:10} {op.expression}")
        return
    if args.proposal is not None and args.curve is None:
        cli.error("a byte proposal requires --curve")
    extra = {}
    if args.inspect:
        require(args.output is None, "inspection never creates an executable")
        data = bounded_file(args.inspect, raster.DATA+256)
    elif args.fuse:
        data = compose(*(bounded_file(p, raster.DATA+256) for p in args.fuse))
    elif args.ops:
        require(all(s in pixels.BY_NAME for s in args.ops), "unknown operation, use --list")
        data = getattr(raster, args.backend)(pixels.recipe(*args.ops))
    else:
        desired = bounded_file(args.curve, 256)
        if args.proposal is None:
            data, extra = compile_curve(desired, args.mode, args.backend)
        else:
            data = fragment_proposal(bytes.fromhex(args.proposal), desired, vector=args.backend == "vector")
    report = {**describe(data), **extra}
    if args.output:
        write_new(args.output, data, executable=True)
    if args.source:
        write_new(args.source, raster.c_source(data).encode())
    if args.response:
        write_new(args.response, raster.lift(data)[2])
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, ImportError) as exc:
        raise SystemExit(f"Unable to create program. {exc}")
