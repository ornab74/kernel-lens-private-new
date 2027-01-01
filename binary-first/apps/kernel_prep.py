"""Create isolated Linux experiments from previously certified predictions."""
from pathlib import Path
from random import Random
import os
import subprocess

import certify
from chain_cases import REAL, table
import chain_eval
from chain_truth import oracle
from datasets import corpus
from guest_images import REPO
from language import DEFAULTS, POLICY, ROOT, require
from local_gate import admits, record
from oracles import expected
from support import h

N = 4096
RATES = (0, 10, 25, 50, 75, 90, 100)
KERNEL = ROOT/"kernel"
COUNT_SOURCE = REPO/"kernel-system/tools/counter.c"
LAB = REPO/"kernel-system"
BASE_FLAGS = ["gcc", "-O2", "-Wall", "-Wextra", "-Werror"]
APPS = ("find", "sort", "http", "png")
ARMS = ("single", "single-filter", "batch", "batch-filter")
RUNS = 8
WARM = 4
HOST = 40


def drops(mix):
    return (N*RATES[mix]+50)//100


def packets(mix):
    """Shuffle exact rejection counts. All packets measure 256 bytes.

    Predicate failures occur at different depths. Serial numbers in the
    payload let the supervisor check identity and order after the interval.
    """
    rng = Random(270101133+mix)
    bad = [True]*drops(mix)+[False]*(N-drops(mix))
    rng.shuffle(bad)
    data, truth = bytearray(), bytearray()
    for i, reject in enumerate(bad):
        packet = bytearray(record(level=rng.randint(5, 7), device=rng.randint(1, 16),
                                  event=rng.randint(1, 32), serial=i))
        if reject:
            p, value = rng.choice(((0, 33), (2, 2), (3, 4), (3, 8), (4, 1), (5, 0),
                                   (6, 0), (6, 33), (7, 1)))
            packet[p] = value
        ok = admits(DEFAULTS["gate"][0], packet)
        require(ok != reject and len(packet) == 256, "wrong expected decision")
        data += packet
        truth.append(int(ok))
    return bytes(data), bytes(truth)


def frames():
    files = {"gate.cbpf": certify.generate("gate", *DEFAULTS["gate"])}
    require(files["gate.cbpf"] == (ROOT/"examples/gate/admit.cbpf").read_bytes(), "gate differs")
    raw = certify.generate("find", *DEFAULTS["find"])
    files["worker.cbpf"] = raw[POLICY:POLICY+120]
    for mix in range(len(RATES)):
        files[f"frames-{mix}"], files[f"expected-{mix}"] = packets(mix)
    return files


def workers():
    files = {}
    real = corpus()
    for k in APPS:
        files[k+".in"] = data = real[k]
        options, text = DEFAULTS[k]
        for i in range(2):
            bits = (*options[:4], i)
            files[f"{k}-{i}"] = certify.generate(k, bits, text)
            code, answer = expected(k, bits, data, text)
            require(code == 0 and files.setdefault(k+".out", answer) == answer, "app contract")
    for k, spec in REAL.items():
        files[k+".in"] = data = table(k)
        files[k+"-1"] = chain_eval.generate(spec)
        (code, answer), _ = oracle(spec, data)
        require(code == 0, "pipe contract")
        files[k+".out"] = answer
    return files


def compile_monitor(tmp, guest):
    # These C programs instrument the measurements only. They play no
    # part in creating the ten subject binaries or either kernel filter.
    path = tmp/("init" if guest else "measure")
    flags = ["-DGUEST", "-static", "-no-pie", "-Wl,--section-start=.work_marker=0x26000000"] if guest else []
    env = {k: v for k, v in os.environ.items() if k not in ("C_INCLUDE_PATH", "LIBRARY_PATH")}
    subprocess.run([*BASE_FLAGS, *flags, KERNEL/"measure.c", "-o", path], check=True, env=env)
    if guest:
        require(b"0000000026000000 T boundary\n" in subprocess.check_output(["nm", path]), "marker")
        prefix = Path(os.environ.get("GLIB_ROOT", "/"))
        subprocess.run([*BASE_FLAGS, "-fPIC", "-shared", "-fvisibility=hidden",
                        "-I"+str(LAB/"vendor"), "-I"+str(prefix/"usr/include/glib-2.0"),
                        "-I"+str(prefix/"usr/lib/x86_64-linux-gnu/glib-2.0/include"),
                        COUNT_SOURCE, "-o", tmp/"counter.so"], check=True, env=env)
    return path


def guest_archive(files):
    data = bytearray()

    def item(name, mode, content=b"", major=0, minor=0):
        encoded = name.encode("ascii")+b"\0"
        fields = (len(data)+1, mode, 0, 0, 2 if mode == 0o40755 else 1, 0,
                  len(content), 0, 0, major, minor, len(encoded), 0)
        data.extend(b"070701"+"".join("%08x" % v for v in fields).encode()+encoded)
        data.extend(bytes(-len(data) % 4))
        data.extend(content)
        data.extend(bytes(-len(data) % 4))

    item("dev", 0o40755)
    item("dev/console", 0o20600, major=5, minor=1)
    item("dev/null", 0o20666, major=1, minor=3)
    for name, contents in sorted(files.items()):
        app = name.split("-")[0] in (*APPS, *REAL) and name.endswith(("-0", "-1"))
        item(name, 0o100755 if app or name == "init" else 0o100444, contents)
    item("TRAILER!!!", 0)
    data.extend(bytes(-len(data) % 512))
    return bytes(data)


def prepare(tmp, guest):
    files = frames()
    launcher = compile_monitor(tmp, guest)
    if guest:
        files.update(workers(), init=launcher.read_bytes())
        for name, data in files.items():
            if name.split("-")[0] in (*APPS, *REAL):
                require(data[POLICY:POLICY+120] == files["worker.cbpf"], "worker filter differs")
        (tmp/"guest.cpio").write_bytes(guest_archive(files))
    else:
        for name, data in files.items():
            (tmp/name).write_bytes(data)
    return {k: (h(blob), len(blob)) for k, blob in files.items()}
