#!/usr/bin/env python3
"""Filter local records on an unnamed Linux datagram pair using a certified schema."""
from argparse import ArgumentParser
from ctypes import addressof, create_string_buffer
from pathlib import Path
import re
import socket
import sys

from language import DEFAULTS, require
from local_gate import Program, SO_ATTACH_FILTER, SO_LOCK_FILTER, admits, record
from proof import describe

# The eight route IDs used in the timing experiment's local Nginx log.
ROUTES = (b"/denied", b"/empty", b"/large", b"/missing", b"/new", b"/queue", b"/small", b"/submit")


def binary_records(stream):
    while True:
        head = stream.read(2)
        if not head:
            return
        require(len(head) == 2, "short frame length")
        n = int.from_bytes(head, "big")
        frame = stream.read(n)
        require(len(frame) == n, "short frame body")
        yield frame, head+frame


def local_http(stream):
    """Encode only the narrow, reproducible local-log format in this experiment."""
    serial = 0
    while True:
        line = stream.readline(242)
        if not line:
            return
        require(len(line) <= 241 and line.endswith(b"\n"), "expected a short LF-terminated line")
        item = re.fullmatch(rb'unix - - \[local\] "GET (/[^? ]+)\?row=\d+ HTTP/1\.1" ([1-5]\d\d) \d+ "-" "local"\n', line)
        require(item and item[1] in ROUTES, "unsupported local access record")
        header = record(level=int(item[2])//100+1, device=1, event=ROUTES.index(item[1])+1,
                        serial=serial)[:16]
        serial += 1
        yield header+line[:-1].ljust(240, b"\0"), line


def process(raw, src, dst, http=False):
    info, reader = describe(raw)
    require(info["target"] == "gate", "expected a recognized telemetry policy")
    bits = tuple(reader.decode(raw)[1].values())
    if http:
        require(bits == DEFAULTS["gate"][0], "use the published error-routing filter")
    data = create_string_buffer(raw)
    program = Program(len(raw)//8, addressof(data))
    tx, rx = socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM)
    passed = offered = 0
    with tx, rx:
        rx.setsockopt(socket.SOL_SOCKET, SO_ATTACH_FILTER, bytes(program))
        rx.setsockopt(socket.SOL_SOCKET, SO_LOCK_FILTER, 1)
        require(rx.getsockopt(socket.SOL_SOCKET, SO_LOCK_FILTER) == 1, "filter not locked")
        rx.setblocking(False)
        tx.settimeout(3)
        for packet, original in (local_http if http else binary_records)(src):
            require(tx.send(packet) == len(packet), "short send")
            try:
                received = rx.recv(65536)
            except BlockingIOError:
                received = None
            require(received == (packet if admits(bits, packet) else None), "kernel decision differs")
            offered += 1
            if received is not None:
                dst.write(original)
                passed += 1
    return offered, passed


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("policy", type=Path)
    cli.add_argument("--local-http", action="store_true", help="replay the lab access log and emit errors")
    args = cli.parse_args()
    try:
        with args.policy.open("rb") as f:
            raw = f.read(153)
        n, accepted = process(raw, sys.stdin.buffer, sys.stdout.buffer, args.local_http)
        sys.stdout.buffer.flush()
    except (OSError, ValueError) as exc:
        cli.error(str(exc))
    print(f"Delivered {accepted} of {n} local records", file=sys.stderr)
