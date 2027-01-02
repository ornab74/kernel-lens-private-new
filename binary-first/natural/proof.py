#!/usr/bin/env python3
"""Make a Linux program from a request, check actions, or recover C from bytes alone."""
from argparse import ArgumentParser
import json
from pathlib import Path
import subprocess
import sys

from program import display
from reader import decode, describe
from recover import recover
from shared import check, encode, read_program, save, sha


def example(path):
    with path.open("rb") as f:
        raw = f.read(16*1024**2+1)
    check(len(raw) <= 16*1024**2, "example exceeds 16 MiB")
    return raw


def outputs(folder, raw, status):
    # Creating and checking the executable comes before source recovery.
    save(folder/"app", raw, executable=True)
    on_disk = read_program(folder/"app")
    check(on_disk == raw, "output changed on disk")
    info = describe(on_disk)
    save(folder/"operations.txt", display(decode(on_disk)).encode())
    c = recover(on_disk)
    save(folder/"recovered.c", c)
    meta = dict(status=status, source_sha256=sha(c), **info)
    save(folder/"manifest.json", encode(meta))
    print(json.dumps(meta, indent=2))
    if status == "PROPOSED":
        print("No behavioral examples supplied. Verify behavior before use.", file=sys.stderr)


def run(args):
    if args.command in ("read", "recover"):
        blob = read_program(args.image)
        if args.command == "recover":
            save(args.output, recover(blob))
        else:
            print(json.dumps(describe(blob), indent=2))
            print(display(decode(blob)), end="")
        return 0
    from local import LIMIT
    from session import generate, screen
    cases = [(example(a), (0, example(b))) for a, b in args.case]
    output = args.directory
    output.mkdir(mode=0o700)
    if args.command == "replay":
        reply = json.loads(example(args.response))
        check(isinstance(reply, dict), "expected a response object")
        entry = reply["model"] if isinstance(reply.get("model"), dict) else reply
        text = entry.get("text")
        check(isinstance(text, str), "expected a text field")
        report, raw = screen(text, cases)
        save(output/"check.json", encode(report))
        status = report["status"]
        if status not in ("PROPOSED", "MATCH"):
            print(json.dumps(report, indent=2), file=sys.stderr)
            return 2
    else:
        prompt = args.request
        if prompt == "-":
            prompt = sys.stdin.read(8193).strip()
        def keep(i, row):
            save(output/f"attempt-{i+1}.json", encode(row))
            print(f'Attempt {i+1} {row["outcome"]["status"]}', file=sys.stderr, flush=True)

        limit = args.limit if args.limit is not None else LIMIT
        reports, raw = generate(prompt, args.socket, cases, args.attempts, limit, keep)
        status = reports[-1]["outcome"]["status"]
        if raw is None:
            print(status, "No accepted file. See the saved attempts.", file=sys.stderr)
            return 2
    outputs(output, raw, status)
    return 0


def main():
    parser = ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    ask = sub.add_parser("ask", help="use a local model on a private Unix socket")
    ask.add_argument("request", help="a natural-language request, or - for stdin")
    ask.add_argument("--socket", required=True, type=Path)
    ask.add_argument("--attempts", default=1, type=int, choices=(1, 2, 3, 4))
    ask.add_argument("--limit", type=int, help="maximum generated tokens, including deliberation")
    replay = sub.add_parser("replay", help="reproduce an earlier model answer with the local byte model")
    replay.add_argument("response", type=Path)
    for command in (ask, replay):
        command.add_argument("directory", type=Path, help="new directory for artifacts, never overwritten")
        command.add_argument("--case", action="append", type=Path, nargs=2, default=[],
                             metavar=("INPUT", "EXPECTED"), help="require these exact bytes and exit status 0")
    read = sub.add_parser("read", help="show operation stream without running an ELF")
    recover_c = sub.add_parser("recover", help="lift an accepted executable into standalone C")
    for command in (read, recover_c):
        command.add_argument("image", type=Path)
    recover_c.add_argument("output", type=Path)
    try:
        return run(parser.parse_args())
    except (ValueError, OSError, KeyError, subprocess.TimeoutExpired) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    sys.exit(main())
