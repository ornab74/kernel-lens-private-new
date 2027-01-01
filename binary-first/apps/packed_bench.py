"""Run the prospectively scheduled compact filter comparison."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from datasets import get
from evidence import keep, load
from guest_images import VERSIONS, reference
from kernel_prep import BASE_FLAGS, COUNT_SOURCE, LAB, N, RATES, frames, guest_archive
from kernel_run import ARGS, CMDLINE, MASK, QEMU, path, tools
from language import DEFAULTS, ROOT, require
from local_gate import admits, record
from packed_validate import generate
from packed_writer import HOME
from support import h, hashes, store

PLAN = HOME/"schedule.json"
FOLDER = HOME/"observations"
BOOTS = 12
WARM = 6
REPEATS = 48
MIXES = (*map(str, RATES), "log1", "log2", "log3", "log4")
VARIANTS = ("single", "single-old", "single-new", "batch", "batch-old", "batch-new")
SOURCES = ("compact/METHODS.md", "compact/measure.c", "compact/validation.json", "compact/proof-apps",
           "kernel/schedule.json", "kernel/results.json", "kernel_prep.py", "kernel_run.py",
           "packed_bench.py", "packed_validate.py", "packed_reader.py", "local_gate.py", "datasets.py",
           "guest_images.py", "evidence.py", "support.py", "inputs/manifest.json", "proof-apps")


def fixtures():
    blobs = frames()
    blobs["short.cbpf"] = generate("gate", *DEFAULTS["gate"])
    require(blobs["short.cbpf"] == (HOME/"admit.cbpf").read_bytes(), "different classifier")
    lines = get("http").splitlines()
    require(len(lines) == N*4, "incomplete log cohort")
    paths = sorted(set(x.split()[5].split(b"?")[0] for x in lines))
    require(len(paths) == 8, "unexpected Nginx routes")
    for k in range(4):
        data, verdict = bytearray(), bytearray()
        for j in range(N):
            i = k*N+j
            line = lines[i]
            code = int(line.split(b'"')[2].split()[0])
            route = paths.index(line.split()[5].split(b"?")[0])+1
            head = record(level=code//100+1, device=1, event=route, serial=i)[:16]
            require(len(line) <= 240, "oversized log")
            packet = head+line.ljust(240, b"\0")
            report = code >= 400
            require(admits(DEFAULTS["gate"][0], packet) == report, "expected error status")
            data.extend(packet)
            verdict.append(int(report))
        data_id = len(RATES)+k
        blobs[f"frames-{data_id}"], blobs[f"expected-{data_id}"] = bytes(data), bytes(verdict)
    return blobs


def tasks():
    return [(VERSIONS[(k+2*r) % len(VERSIONS)], r)
            for r in range(BOOTS) for k in range(len(VERSIONS))]


def register():
    files = fixtures()
    spec = dict(inputs={k: [h(v), len(v)] for k, v in files.items()},
                accepted=[sum(files[f"expected-{n}"]) for n in range(len(MIXES))],
                kernels={v: reference(v)["image"] for v in VERSIONS}, tasks=tasks(),
                mixes=MIXES, arms=VARIANTS, control=h(COUNT_SOURCE.read_bytes()),
                sources=hashes(*SOURCES), warm=WARM, repeats=REPEATS,
                header=h((LAB/"vendor/qemu-plugin.h").read_bytes()))
    store(PLAN, spec, True)
    print("Locked", h(PLAN.read_bytes()), "accepted", spec["accepted"])


def read_plan():
    spec = json.loads(PLAN.read_bytes())
    require(spec["sources"] == hashes(*SOURCES) and spec["tasks"] == [list(t) for t in tasks()]
            and spec["mixes"] == list(MIXES) and spec["arms"] == list(VARIANTS), "schedule drift")
    return spec


def prepare(tmp, guest, plan):
    blobs = fixtures()
    require({k: [h(v), len(v)] for k, v in blobs.items()} == plan["inputs"], "data drift")
    mode = ["-DGUEST", "-static", "-no-pie", "-Wl,--section-start=.work_marker=0x26000000"] if guest else []
    exe = tmp/("init" if guest else "measure")
    env = {k: v for k, v in os.environ.items() if k not in ("C_INCLUDE_PATH", "LIBRARY_PATH")}
    subprocess.run([*BASE_FLAGS, *mode, HOME/"measure.c", "-o", exe], env=env, check=True)
    if guest:
        require(b"0000000026000000 T boundary\n" in subprocess.check_output(["nm", exe]), "marker")
        require(h(COUNT_SOURCE.read_bytes()) == plan["control"]
                and h((LAB/"vendor/qemu-plugin.h").read_bytes()) == plan["header"], "counter drift")
        prefix = Path(os.environ.get("GLIB_ROOT", "/"))
        subprocess.run([*BASE_FLAGS, "-fPIC", "-shared", "-fvisibility=hidden",
                        "-I"+str(LAB/"vendor"), "-I"+str(prefix/"usr/include/glib-2.0"),
                        "-I"+str(prefix/"usr/lib/x86_64-linux-gnu/glib-2.0/include"),
                        COUNT_SOURCE, "-o", tmp/"counter.so"], check=True, env=env)
        blobs["init"] = exe.read_bytes()
        (tmp/"guest.cpio").write_bytes(guest_archive(blobs))
    else:
        for name, raw in blobs.items():
            (tmp/name).write_bytes(raw)
    return tools(tmp, guest)


def arm_order(r):
    for i in range(len(MIXES)):
        mix = (i+r) % len(MIXES)
        for j in range(6):
            yield mix, (r+mix+(j if r % 12 < 6 else 5-j)) % 6


def validate(doc, plan, v, r):
    guest = v != "host"
    require(doc["plan"] == h(PLAN.read_bytes()) and doc["version"] == v and doc["run"] == r
            and doc["rc"] == 0 and not doc["errors"], "command or identity")
    log = doc["serial"]
    require(not re.search(r"WARNING:|BUG:|panic|Oops:|sanitizer|GUEST_FAILED|MEASUREMENT_FAILURE",
                          log, re.I), "unexpected diagnostic")
    rows = [s for s in log.splitlines() if MASK.match(s)]
    if guest:
        require((v, r) in tasks() and doc["image"] == plan["kernels"][v]
                and rows.pop(0) == f"GUEST {v} {r}", "guest identity")
    require(rows.pop(0) == "CHECK seccomp 2 6", "seccomp")
    require(rows.pop() == ("GUEST_OK" if guest else "HOST_OK"), "harness failure")
    counts = []
    if guest:
        require(rows.pop(0) == "MARK start" and rows.pop() == "MARK finish", "markers")
        counts = [tuple(map(int, s.split(","))) for s in doc["csv"].splitlines()]
        require(len(counts) == 68 and all(idx == i for i, (idx, _, _) in enumerate(counts, 1)), "interval count")
        for _, high, low in (counts[0], counts[-1]):
            require(high == 0 and 0 < low < 200, "empty marker")
    order = [(run, m, a) for run in ([r] if guest else range(WARM+REPEATS)) for m, a in arm_order(run)]
    output = {}
    for i, (key, line) in enumerate(zip(order, rows, strict=True), 1):
        run, mix, arm = key
        accepted = plan["accepted"][mix]
        reached = accepted if arm % 3 else N
        label, elapsed = line.rsplit(" ", 1)
        require(label == f"GATE {run} {mix} {arm} {reached} {accepted}" and key not in output,
                "decisions, order or delivered count differ")
        if guest:
            _, high, low = counts[i]
            require(elapsed == "0" and 1000 < high < 2**62 and 100 < low < 2**62, "short interval")
            output[key] = (high, low, high+low)
        else:
            require(elapsed.isdecimal() and int(elapsed) > 0, "host clock")
            output[key] = (int(elapsed),)
    return output


def collect(folder, tmp, images, v, r, plan, info):
    dest = path(folder, v, r)
    if dest.exists():
        validate(load(dest), plan, v, r)
        return
    doc = dict(plan=h(PLAN.read_bytes()), environment=info, version=v, run=r)
    if v == "host":
        cmd = [tmp/"measure", "0", str(WARM+REPEATS)]
    else:
        image = images/v
        doc["image"] = h(image.read_bytes())
        require(doc["image"] == plan["kernels"][v], "unexpected image")
        counter = tmp/f"c-{v}-{r}"
        fw = Path(os.environ.get("QEMU_DATA", "/usr/share/qemu"))
        cmd = [QEMU, *ARGS, "-L", fw, "-bios", fw/"qboot.rom", "-kernel", image, "-initrd",
               tmp/"guest.cpio", "-append", CMDLINE+str(r), "-plugin",
               str(tmp/"counter.so")+",log="+str(counter)]
    p = subprocess.run(cmd, cwd=tmp, capture_output=True, timeout=360)
    doc.update(serial=p.stdout.decode("ascii"), errors=p.stderr.decode(), rc=p.returncode)
    if v != "host":
        doc["csv"] = counter.read_text()
    keep(dest, doc, True)
    validate(doc, plan, v, r)
    print(v, r, "validated", flush=True)


def start(guest, folder, images, workers, cpu):
    require(1 <= workers <= 4, "parallelism")
    plan = read_plan()
    if guest:
        require(images is not None, "kernel images missing")
        images = images.resolve()
    else:
        os.sched_setaffinity(0, {cpu if cpu is not None else max(os.sched_getaffinity(0))})
    with TemporaryDirectory() as d:
        tmp = Path(d)
        info = prepare(tmp, guest, plan)
        if guest:
            def work(key):
                collect(folder, tmp, images, *key, plan, info)
            with ThreadPoolExecutor(max_workers=workers) as pool:
                list(pool.map(work, tasks()))
        else:
            collect(folder, tmp, images, "host", 0, plan, info)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("register", "host", "guests"))
    cli.add_argument("--images", type=Path)
    cli.add_argument("--workers", type=int, default=1)
    cli.add_argument("--cpu", type=int)
    cli.add_argument("--folder", type=Path, default=FOLDER)
    args = cli.parse_args()
    if args.action == "register":
        register()
    else:
        start(args.action == "guests", args.folder, args.images, args.workers, args.cpu)
