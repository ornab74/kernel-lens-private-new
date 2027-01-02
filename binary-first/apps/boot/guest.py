"""Rebuild the test image. The generated programs and policies stay outside the guest."""
from pathlib import Path
import json
import os
import subprocess

from app import write
from guest_images import VERSIONS
from kernel_prep import BASE_FLAGS, COUNT_SOURCE, LAB, RATES
from kernel_run import ARGS, CMDLINE, tools
from language import ROOT, require
from packed_bench import fixtures
from support import h, hashes
from table.data import data
from wide_data import fixture

HOME = ROOT/"boot"
PLAN = HOME/"schedule.json"
OUT = HOME/"observations"
INPUT = ("boot/PLAN.md", "boot/check.c", "boot/guest.py", "boot/run.py", "kernel/measure.c",
         "kernel_run.py", "kernel_prep.py", "app.py", "wide/proof-apps", "table/proof-table",
         "wide/schedule.json", "table/schedule.json", "packed_bench.py", "compact/admit.cbpf",
         "compact/schedule.json", "inputs/manifest.json", "wide/inputs/sources.json", "table/data.json",
         "wide_data.py", "table/data.py", "support.py", "evidence.py")
EXES = ("init", "writer", "tables")
OPTIONS = [*ARGS, "-append", CMDLINE+"proof"]


def contents():
    wide = json.loads((ROOT/"wide/schedule.json").read_bytes())["cases"]
    tables = json.loads((ROOT/"table/schedule.json").read_bytes())["cases"]
    packets = fixtures()
    numbers = range(len(RATES), len(RATES)+4)
    messages = b"".join(packets[f"frames-{i}"] for i in numbers)
    decisions = b"".join(packets[f"expected-{i}"] for i in numbers)
    require(len(decisions) == 16384 and sum(decisions) == 5734, "traffic")
    original = [messages[j+16:j+256].rstrip(b"\0") for j in range(0, len(messages), 256)]
    log = b"".join(p+b"\n" for p in original if int(p.split(b'"')[2].split()[0]) >= 400)
    require(log == b"".join(p+b"\n" for p, ok in zip(original, decisions, strict=True) if ok), "log")
    files = {"writer": (ROOT/"wide/proof-apps").read_bytes(), "tables": (ROOT/"table/proof-table").read_bytes(),
             "bad.prompt": b"column 2 | plus 1 | unknown\n", "messages": messages, "verdicts": decisions,
             "table.in": data()}
    jobs, expected_images = [], []

    def job(name, writer, text, sha, inp="", out="", count=0):
        info, raw = write(text)
        require(info["sha256"] == sha and info["bytes"] == (80 if name == "gate" else 4608),
                "published binary changed "+name)
        files[name+".prompt"] = text.encode()+b"\n"
        expected_images.append(raw)
        jobs.append(dict(name=name, writer=writer, input=inp, size=len(raw), image=sha, output=out, count=count))

    def example(name):
        return (ROOT/"examples"/name/"prompt.txt").read_text().strip()

    for name in ("find", "sort", "png"):
        row = wide["fresh-"+name]
        files[name+".in"] = fixture(name)
        require(h(files[name+".in"]) == row["input"], "application input")
        job(name, "writer", row["prompt"], row["revised"], name+".in", row["answer"], row["output"])
    job("gate", "writer", example("gate"), h((ROOT/"compact/admit.cbpf").read_bytes()))
    errors = b"403,1639,18029,11,11\n404,2457,29484,12,12\n503,1638,19656,12,12\n"
    job("http", "writer", example("http"), h((ROOT/"wide/examples/http/app").read_bytes()),
        "work/errors.log", h(errors), len(errors))
    for name, source in [("query", "broad-annotate"), ("stats", "size-stats"), ("hist", "size-histogram")]:
        row = tables[source]
        require(h(files["table.in"]) == row["input"], "table input")
        job(name, "tables", row["prompt"], row["image"], "table.in", row["output"], row["result_bytes"])
    return files, jobs, expected_images, log


def archive(files):
    """Deterministic newc records. Ordinary inputs are mode 0444."""
    raw = bytearray()
    index = {}

    def add(name, mode, body=b"", major=0, minor=0):
        token = name.encode()+b"\0"
        fields = (1+len(index), mode, 0, 0, 2 if mode == 0o40755 else 1, 0,
                  len(body), 0, 0, major, minor, len(token), 0)
        raw.extend(b"070701"+"".join(f"{x:08x}" for x in fields).encode()+token)
        raw.extend(bytes(-len(raw) % 4))
        raw.extend(body)
        raw.extend(bytes(-len(raw) % 4))
        index[name] = dict(mode=oct(mode), bytes=len(body), sha256=h(body))

    add("dev", 0o40755)
    add("dev/console", 0o20600, major=5, minor=1)
    add("dev/null", 0o20666, major=1, minor=3)
    for name, value in sorted(files.items()):
        require((name in EXES) == value.startswith(b"\x7fELF"), "executable inventory")
        add(name, 0o100755 if name in EXES else 0o100444, value)
    add("TRAILER!!!", 0)
    raw.extend(bytes(-len(raw) % 512))
    return bytes(raw), index


def prepare(tmp):
    files, jobs, excluded, log = contents()
    lines = [f'#define ERROR_BYTES {len(log)}', f'#define ERROR_SHA "{h(log)}"',
             "static const struct job jobs[] = {"]
    for j in jobs:
        lines.append('    {"%(name)s", "./%(writer)s", "%(input)s", %(size)d, %(count)d, '
                     '"%(image)s", "%(output)s"},' % j)
    lines.append("};\n")
    (tmp/"contracts.h").write_text("\n".join(lines))
    env = {k: v for k, v in os.environ.items() if k not in ("C_INCLUDE_PATH", "LIBRARY_PATH")}
    subprocess.run([*BASE_FLAGS, "-DGUEST", "-static", "-no-pie", "-Wl,--section-start=.work_marker=0x26000000",
                    "-I"+str(tmp), HOME/"check.c", "-o", tmp/"init", "-lcrypto"], check=True, env=env)
    require(b"0000000026000000 T boundary\n" in subprocess.check_output(["nm", tmp/"init"]), "marker")
    require(b"INTERP" not in subprocess.check_output(["readelf", "-lW", tmp/"init"]), "supervisor linkage")
    prefix = Path(os.environ.get("GLIB_ROOT", "/"))
    header = LAB/"vendor/qemu-plugin.h"
    subprocess.run([*BASE_FLAGS, "-fPIC", "-shared", "-fvisibility=hidden", "-I"+str(header.parent),
                    "-I"+str(prefix/"usr/include/glib-2.0"),
                    "-I"+str(prefix/"usr/lib/x86_64-linux-gnu/glib-2.0/include"),
                    COUNT_SOURCE, "-o", tmp/"counter.so"], check=True, env=env)
    files["init"] = (tmp/"init").read_bytes()
    raw, index = archive(files)
    require(not any(image in raw for image in excluded), "a target already occurs in the guest image")
    (tmp/"guest.cpio").write_bytes(raw)
    prior = json.loads((ROOT/"wide/schedule.json").read_bytes())
    require(h(COUNT_SOURCE.read_bytes()) == prior["counter"] and h(header.read_bytes()) == prior["header"]
            and set(VERSIONS) == set(prior["kernels"]), "kernel measurement configuration")
    plan = dict(input=hashes(*INPUT), images=prior["kernels"], header=prior["header"], counter=prior["counter"],
                jobs=jobs, executables=sorted(EXES), inventory=index, options=OPTIONS, errors=h(log),
                excluded=len(excluded))
    return plan, tools(tmp, True)
