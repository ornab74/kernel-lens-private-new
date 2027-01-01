"""Run a locked study without writing to the host kernel or attaching network devices."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

from evidence import keep, load
from guest_images import REVISION, VERSIONS, reference
from kernel_prep import (APPS, ARMS, COUNT_SOURCE, HOST, KERNEL, LAB, N, RATES,
                         REAL, RUNS, WARM, drops, prepare)
from language import ROOT, require
from support import h, hashes, store

PLAN = KERNEL/"schedule.json"
RESULTS = KERNEL/"observations"
SOURCES = ("kernel/measure.c", "kernel/PLAN.md", "kernel_run.py", "kernel_prep.py",
           "guest_images.py", "proof-apps", "proof-pipe", "local_gate.py", "evidence.py",
           "inputs/manifest.json", "inputs/tables.json", "oracles.py", "chain_truth.py",
           "predictions.json", "chains.json", "chain_cases.py", "datasets.py")
QEMU = "qemu-system-x86_64"
ARGS = ["-nodefaults", "-no-user-config", "-display", "none", "-monitor", "none",
        "-serial", "stdio", "-nic", "none", "-no-reboot", "-machine", "pc,accel=tcg",
        "-cpu", "max", "-smp", "1", "-m", "768M", "-rtc", "base=2027-01-01T00:00:00,clock=vm",
        "-icount", "shift=1,align=off,sleep=off"]
CMDLINE = "console=ttyS0,115200 panic=1 loglevel=4 kunit.enable=0 -- "
MASK = re.compile(r"^(CHECK|MARK|APP|GATE|GUEST|HOST|MEASUREMENT)[_ ]")


def identity():
    return hashes(*SOURCES)


def coordinates():
    return [(VERSIONS[(i+r) % len(VERSIONS)], r)
            for r in range(RUNS) for i in range(len(VERSIONS))]


def register():
    with TemporaryDirectory() as d:
        tmp = Path(d)
        files = prepare(tmp, True)
        plan = dict(version=1, sources=identity(), artifacts=REVISION,
                    kernels={v: reference(v)["image"] for v in VERSIONS},
                    counter=h(COUNT_SOURCE.read_bytes()), header=h((LAB/"vendor/qemu-plugin.h").read_bytes()),
                    files={k: v for k, v in files.items() if k != "init"},
                    workload=dict(rates=RATES, n=N, arms=ARMS, warm=WARM, host=HOST,
                                  guest=coordinates()), qemu=ARGS, append=CMDLINE)
        store(PLAN, plan, True)
        print("schedule", digest(), len(files)-1, "files")


def digest():
    return h(PLAN.read_bytes())


def load_plan():
    plan = json.loads(PLAN.read_bytes())
    require(identity() == plan["sources"] and tuple(plan["kernels"]) == tuple(sorted(VERSIONS)),
            "changed measurement protocol")
    return plan


def expected_lines(plan, r, guest):
    rows = []
    if guest:
        rows.append("MARK start")
        for i in range(4):
            slot = (i+r) % 4
            key = APPS[slot]
            for flag in ((r+slot) % 2, 1-(r+slot) % 2):
                rows.append(f'APP {key} {flag} {plan["files"][key+".out"][1]}')
        for key in REAL:
            rows.append(f'APP {key} 1 {plan["files"][key+".out"][1]}')
    for i in range(len(RATES)):
        m = (i+r) % len(RATES)
        accepted = N-drops(m)
        for j in range(4):
            arm = (r+m+(j if r % 8 < 4 else 3-j)) % 4
            delivered = accepted if arm % 2 else N
            rows.append(f"GATE {r} {m} {arm} {delivered} {accepted}")
    if guest:
        rows.append("MARK finish")
    return rows


def check(doc, plan, version, run):
    guest = version != "host"
    require(doc["schedule"] == digest() and doc["version"] == version and doc["run"] == run
            and not doc["errors"] and doc["returncode"] == 0, "execution failed or identity differs")
    log = doc["serial"]
    require(not re.search(r"WARNING:|BUG:|panic|Oops:|sanitizer|GUEST_FAILED|MEASUREMENT_FAILURE",
                          log, re.I), "kernel or harness warning")
    rows = [s for s in log.splitlines() if MASK.match(s)]
    if guest:
        require(doc["image"] == plan["kernels"][version] and (version, run) in coordinates(),
                "unexpected kernel or run")
        require(rows.pop(0) == f"GUEST {version} {run}", "guest identity")
    require(rows.pop(0) == "CHECK seccomp 2 6", "filter control failed")
    require(rows.pop() == ("GUEST_OK" if guest else "HOST_OK"), "incomplete run")
    order = [s for r in ([run] if guest else range(WARM+HOST)) for s in expected_lines(plan, r, guest)]
    require(len(order) == len(rows), "unexpected marker count")
    counts = None
    if guest:
        counts = [list(map(int, line.split(","))) for line in doc["csv"].splitlines()]
        require(len(counts) == len(rows) == 40, "counter and marker alignment")
    out = {}
    for i, (expect, line) in enumerate(zip(order, rows, strict=True), 1):
        if line.startswith("GATE "):
            prefix, stamp = line.rsplit(" ", 1)
            require(prefix == expect and stamp.isdecimal() and (int(stamp) == 0 if guest else int(stamp) > 0),
                    "gate or timing mismatch")
            _, r, mix, arm, _, _ = prefix.split()
            key = (int(r), "gate", int(mix), int(arm))
        else:
            require(line == expect, "application output or marker mismatch")
            parts = line.split()
            key = (run, parts[1], -1, int(parts[2]) if parts[0] == "APP" else -1)
        if guest:
            idx, high, low = counts[i-1]
            require(idx == i and 0 <= high < 2**62 and 0 < low < 2**62, "bad counts")
            if line.startswith("MARK "):
                require(high == 0 and low < 200, "control interval noise")
            else:
                require(high > 1000 and low > 100, "short interval")
            value = (high, low, high+low)
        else:
            value = (int(stamp),)
        require(key not in out, "duplicate interval")
        out[key] = value
    return out


def tools(tmp, guest):
    names = [tmp/"init", tmp/"guest.cpio", tmp/"counter.so"] if guest else [tmp/"measure"]
    result = dict(gcc=subprocess.check_output(["gcc", "--version"], text=True).splitlines()[0],
                  gcc_hash=h(Path(shutil.which("gcc")).read_bytes()))
    if guest:
        fw = Path(os.environ.get("QEMU_DATA", "/usr/share/qemu"))
        names += [Path(shutil.which(QEMU)), fw/"qboot.rom"]
        result["qemu"] = subprocess.check_output([QEMU, "--version"], text=True).splitlines()[0]
    else:
        result.update(system=platform.system(), host_release=platform.release(), machine=platform.machine(),
                      cpu=sorted(os.sched_getaffinity(0)), cpu_model=next(
                          s.split(":", 1)[1].strip() for s in Path("/proc/cpuinfo").read_text().splitlines()
                          if s.startswith("model name")))
    result["tools"] = {p.name: h(p.read_bytes()) for p in names}
    return result


def path(folder, v, r):
    return folder/f"{v}-{r}.json.gz"


def collect(tmp, target, images, v, run, plan, info):
    guest = v != "host"
    dest = path(target, v, run)
    if dest.exists():
        check(load(dest), plan, v, run)
        return
    doc = dict(schedule=digest(), version=v, run=run, environment=info)
    if guest:
        image = images/v
        doc["image"] = h(image.read_bytes())
        require(doc["image"] == plan["kernels"][v], "kernel image differs")
        counter = tmp/f"{v}-{run}.csv"
        fw = Path(os.environ.get("QEMU_DATA", "/usr/share/qemu"))
        cmd = [QEMU, *ARGS, "-L", fw, "-bios", fw/"qboot.rom", "-kernel", image,
               "-initrd", tmp/"guest.cpio", "-append", CMDLINE+str(run), "-plugin",
               str(tmp/"counter.so")+",log="+str(counter)]
    else:
        cmd = [tmp/"measure", "0", str(WARM+HOST)]
    proc = subprocess.run(cmd, cwd=tmp, capture_output=True, timeout=360)
    doc.update(returncode=proc.returncode, serial=proc.stdout.decode("ascii"), errors=proc.stderr.decode())
    if guest:
        doc["csv"] = counter.read_text()
    keep(dest, doc, True)
    check(doc, plan, v, run)
    print(v, run, "validated", flush=True)


def run_all(guest, images, target, workers, cpu):
    require(1 <= workers <= 4 and (not guest or images is not None), "configuration")
    plan = load_plan()
    target = target.resolve()
    if guest:
        require(h(COUNT_SOURCE.read_bytes()) == plan["counter"]
                and h((LAB/"vendor/qemu-plugin.h").read_bytes()) == plan["header"], "instrumentation")
        images = images.resolve()
    else:
        os.sched_setaffinity(0, {cpu if cpu is not None else max(os.sched_getaffinity(0))})
    with TemporaryDirectory() as temp:
        tmp = Path(temp)
        files = prepare(tmp, guest)
        require(all(plan["files"][k] == list(value) for k, value in files.items() if k != "init")
                and (not guest or set(files) == set(plan["files"]) | {"init"}), "input drift")
        env = tools(tmp, guest)
        if guest:
            def work(key):
                collect(tmp, target, images, *key, plan, env)
            with ThreadPoolExecutor(max_workers=workers) as pool:
                list(pool.map(work, coordinates()))
        else:
            collect(tmp, target, images, "host", 0, plan, env)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("register", "host", "guests"))
    cli.add_argument("--images", type=Path)
    cli.add_argument("--workers", type=int, default=1)
    cli.add_argument("--cpu", type=int)
    cli.add_argument("--target", type=Path, default=RESULTS)
    args = cli.parse_args()
    if args.action == "register":
        register()
    else:
        run_all(args.action == "guests", args.images, args.target, args.workers, args.cpu)
