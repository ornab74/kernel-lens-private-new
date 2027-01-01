"""Repeat packet and executable contracts for the compact model."""
from argparse import ArgumentParser
import json
from ctypes import addressof, create_string_buffer
from pathlib import Path
from socket import AF_UNIX, SOCK_DGRAM, SOL_SOCKET, socketpair
from struct import pack
import subprocess
from tempfile import TemporaryDirectory

import certify
from language import DEFAULTS, ROOT, choices, command, name, require
from local_gate import SO_ATTACH_FILTER, SO_LOCK_FILTER, Program, admits
import packed_reader
from packed_writer import HOME, WRITER, compact
from probes import frames
from support import build, check_process, h, hashes, store


def generate(k, bits, text=b""):
    raw = subprocess.check_output([WRITER], input=command(k, bits, text)+b"\n", timeout=5, env={})
    if k != "gate":
        require(raw == certify.generate(k, bits, text), "other application changed")
    else:
        fields, _ = packed_reader.certify(raw)
        require(raw == compact(bits) and tuple(fields.values()) == bits, "policy mismatch")
    return raw


def exercise(raw, tests, expected):
    packed_reader.certify(raw)
    storage = create_string_buffer(raw)
    program = Program(len(raw)//8, addressof(storage))
    tx, rx = socketpair(AF_UNIX, SOCK_DGRAM)
    with tx, rx:
        rx.setsockopt(SOL_SOCKET, SO_ATTACH_FILTER, bytes(program))
        rx.setsockopt(SOL_SOCKET, SO_LOCK_FILTER, 1)
        require(rx.getsockopt(SOL_SOCKET, SO_LOCK_FILTER) == 1, "not locked")
        rx.setblocking(False)
        tx.settimeout(2)
        for data, verdict in zip(tests, expected, strict=True):
            require(tx.send(data) == len(data), "incomplete transmission")
            try:
                got = rx.recv(65536)
            except BlockingIOError:
                got = None
            require(got == (data if verdict else None), "wrong admission or altered payload")


def run(folder, bits, compilers, create):
    raw = generate("gate", bits)
    fields, count = packed_reader.certify(raw)
    c = packed_reader.source(raw)
    data = list(frames(bits))
    truth = [admits(bits, frame) for frame in data]
    exercise(raw, data, truth)
    labeled = b"".join(pack(">H", len(frame))+frame for frame in data)
    expected = b"".join(b"accept\n" if ok else b"drop\n" for ok in truth)
    for cc in compilers:
        path = folder/cc
        build(cc, path, c)
        check_process([path], labeled, (0, expected), ("gate", bits, cc))
    if bits == DEFAULTS["gate"][0]:
        certify.new_or_same(HOME/"admit.cbpf", raw, create)
        certify.new_or_same(HOME/"recovered.c", c, create)
    return dict(policy=h(raw), headers=count, packet_decisions=len(truth), accepted=sum(truth),
                verdicts=h(expected), packets=h(labeled), source=h(c), fields=fields)


def main(create=False, tiny=False):
    require(not create or tiny, "collect both compilers")
    compilers = ("gcc", "tcc") if tiny else ("gcc",)
    untouched = {}
    for key in ("find", "sort", "http", "png"):
        for bits in choices():
            untouched[name(key, bits)] = h(generate(key, bits, DEFAULTS[key][1]))
    with TemporaryDirectory() as tmp:
        results = {name("gate", b): run(Path(tmp), b, compilers, create) for b in choices()}
    headers = sum(v["headers"] for v in results.values())
    packets = sum(v["packet_decisions"] for v in results.values())
    old = json.loads((ROOT/"validation.json").read_bytes())["records"]
    require(all(old[key]["decisions"] == val["verdicts"] and old[key]["input"] == val["packets"]
                for key, val in results.items()), "old experiment differed")
    record = dict(unchanged=untouched, results=results, packets=packets, headers=headers,
                  dependencies=hashes("packed_validate.py", "packed_reader.py", "packed_writer.py",
                                      "compact/training.json", "validation.json", "source/gate.inc"))
    store(HOME/"validation.json", record, create)
    print(len(untouched), "identical apps", len(results), "policies", headers, "headers", packets,
          "packets", *compilers)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--tiny", action="store_true")
    cli.add_argument("--create", action="store_true")
    main(**vars(cli.parse_args()))
