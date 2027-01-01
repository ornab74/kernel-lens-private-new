"""A paired comparison of the original and revised programs on identical inputs."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
from random import Random
import signal
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns as clock

import benchmark
from evidence import load, keep
from guest_images import VERSIONS, reference
from kernel_prep import BASE_FLAGS, COUNT_SOURCE, LAB, guest_archive
from kernel_run import ARGS, CMDLINE, MASK, QEMU, path, tools
from language import POLICY, ROOT, require
from support import binary, build, h, hashes, store
from wide_data import HOME, NAMES, FIXED, QUERIES, fixture
import wide_reader
from wide_validate import write


PLAN = HOME/"schedule.json"
DEST = HOME/"observations"
WARM, ROUNDS, RUNS, SEED = 2, 12, 8, 429848
METHODS = ("original", "revised", "gcc", "tcc")
SOURCES = ("wide/TIMING.md", "wide/measure.c", "wide_data.py", "wide/inputs/sources.json",
           "wide/training.json", "wide/validation.json", "wide_reader.py", "wide_bench.py", "wide_validate.py",
           "wide/proof-apps", "wide/proof-pipe", "kernel/measure.c", "kernel_run.py", "kernel_prep.py",
           "timing/schedule.json", "proof-apps", "proof-pipe", "support.py", "benchmark.py")


def tasks():
    return [(VERSIONS[(j+r) % len(VERSIONS)], r)
            for r in range(RUNS) for j in range(len(VERSIONS))]


def fresh():
    for k in NAMES:
        data = fixture(k)
        case = (benchmark.fixed(k, FIXED[k][0], data) if k in FIXED and k != "find" else
                benchmark.pipeline(k, "fresh", QUERIES[k], data) if k in QUERIES else None)
        if k == "find":
            from certify import generate
            from language import WRITER, command
            from oracles import expected
            import readback
            bits, term = FIXED[k]
            raw = generate(k, bits, term)
            truth = expected(k, bits, data, term)
            require(truth[0] == 0, "search reference")
            case = benchmark.Case(k, "fresh", WRITER, command(k, bits, term), raw, None,
                                  readback.source(raw), data, truth[1])
        case.group, case.key = "fresh", "fresh-"+k
        yield case


def cases():
    prior = benchmark.plan()["cases"]
    for case in benchmark.cases():
        if case.group != "gate":
            require(case.describe() == prior[case.key], "different first experiment")
            yield case
    yield from fresh()


def identify(case):
    revised = write(case.prompt)
    c = wide_reader.source(revised)
    require(revised != case.raw and c.split(b"\n", 1)[1] == case.source.split(b"\n", 1)[1],
            "program identity or behavior")
    return revised, dict(group=case.group, original=h(case.raw), revised=h(revised),
                         prompt=case.prompt.decode(), source=h(case.source), input=h(case.data),
                         bytes=len(case.data), answer=h(case.answer), output=len(case.answer))


def order(index):
    rng = Random(SEED)
    keys = sorted(index)
    for r in range(WARM+ROUNDS):
        for k in rng.sample(keys, len(keys)):
            for method in rng.sample(METHODS, len(METHODS)):
                yield r, k, method


def register():
    index = {case.key: identify(case)[1] for case in cases()}
    require(len(index) == 93, "wrong case count")
    doc = dict(seed=SEED, cases=index, warm=WARM, rounds=ROUNDS, methods=METHODS,
               kernels={v: reference(v)["image"] for v in VERSIONS},
               guests=tasks(), source=hashes(*SOURCES), counter=h(COUNT_SOURCE.read_bytes()),
               header=h((LAB/"vendor/qemu-plugin.h").read_bytes()))
    store(PLAN, doc, True)
    print(h(PLAN.read_bytes()), "cases", len(index), "guest boots", len(tasks()))


def schedule():
    plan = json.loads(PLAN.read_bytes())
    require(plan["source"] == hashes(*SOURCES) and plan["guests"] == [list(t) for t in tasks()],
            "changed protocol")
    return plan


def host(folder, cpu):
    plan = schedule()
    os.sched_setaffinity(0, {cpu if cpu is not None else max(os.sched_getaffinity(0))})
    dest = folder/"host.json.gz"
    require(not dest.exists(), "use a fresh directory")
    info = benchmark.metadata()
    with TemporaryDirectory() as d:
        tmp = Path(d)
        require(subprocess.check_output(["stat", "-f", "-c", "%T", tmp]).strip() == b"tmpfs", "tmpfs")
        answers = {}
        for case in cases():
            revised, row = identify(case)
            require(row == plan["cases"][case.key], "changed case")
            bucket = tmp/case.key
            bucket.mkdir()
            binary(bucket/"original", case.raw)
            binary(bucket/"revised", revised)
            for cc in ("gcc", "tcc"):
                build(cc, bucket/cc, case.source)
            (bucket/"input").write_bytes(case.data)
            answers[case.key] = case.answer
        seen, rows = None, []
        env = {"LC_ALL": "C", "PATH": os.defpath}
        for r, k, method in order(plan["cases"]):
            if seen != r:
                print("Timing round", r, flush=True)
                seen = r
            bucket = tmp/k
            exe, src, target = bucket/method, bucket/"input", tmp/"answer"
            signal.alarm(60)
            t0 = clock()
            with src.open("rb") as inp, target.open("xb") as out:
                p = subprocess.run([exe], stdin=inp, stdout=out, stderr=subprocess.PIPE, env=env)
            elapsed = clock()-t0
            signal.alarm(0)
            require(p.returncode == 0 and not p.stderr and target.read_bytes() == answers[k],
                    ("output mismatch", r, k, method))
            rows.append([r, k, method, elapsed])
            target.unlink()
    keep(dest, dict(plan=h(PLAN.read_bytes()), environment=info, times=rows), True)
    print("Host trials", len(rows))


def prepare(tmp, plan):
    files = {}
    for case in fresh():
        key = case.key.removeprefix("fresh-")
        new, item = identify(case)
        require(item == plan["cases"][case.key], "guest case")
        files[key+".in"] = case.data
        files[key+".out"] = case.answer
        files[key+"-0"], files[key+"-1"] = case.raw, new
        for exe in (case.raw, new):
            policy = exe[POLICY:POLICY+120]
            require(files.setdefault("worker.cbpf", policy) == policy, "changed worker filter")
    require(h(COUNT_SOURCE.read_bytes()) == plan["counter"] and
            h((LAB/"vendor/qemu-plugin.h").read_bytes()) == plan["header"], "instrumentation")
    env = {k: v for k, v in os.environ.items() if k not in ("C_INCLUDE_PATH", "LIBRARY_PATH")}
    subprocess.run([*BASE_FLAGS, "-DGUEST", "-static", "-no-pie", "-Wl,--section-start=.work_marker=0x26000000",
                    HOME/"measure.c", "-o", tmp/"init"], env=env, check=True)
    require(b"0000000026000000 T boundary\n" in subprocess.check_output(["nm", tmp/"init"]), "marker")
    prefix = Path(os.environ.get("GLIB_ROOT", "/"))
    subprocess.run([*BASE_FLAGS, "-fPIC", "-shared", "-fvisibility=hidden", "-I"+str(LAB/"vendor"),
                    "-I"+str(prefix/"usr/include/glib-2.0"),
                    "-I"+str(prefix/"usr/lib/x86_64-linux-gnu/glib-2.0/include"),
                    COUNT_SOURCE, "-o", tmp/"counter.so"], check=True, env=env)
    files["init"] = (tmp/"init").read_bytes()
    (tmp/"guest.cpio").write_bytes(guest_archive(files))
    return tools(tmp, True)


def check(doc, plan, v, run):
    require(doc["plan"] == h(PLAN.read_bytes()) and (v, run) in tasks() and
            doc["image"] == plan["kernels"][v] and not doc["errors"] and doc["rc"] == 0, "guest identity")
    log = doc["serial"]
    require(not any(t.lower() in log.lower() for t in ("BUG:", "Oops:", "WARNING:", "panic", "GUEST_FAILED",
                                                         "MEASUREMENT_FAILURE")), "guest diagnostic")
    rows = [s for s in log.splitlines() if MASK.match(s)]
    require(rows[:3] == [f"GUEST {v} {run}", "CHECK seccomp 2 6", "MARK start"]
            and rows[-2:] == ["MARK finish", "GUEST_OK"] and len(rows) == 17, "guest controls")
    counts = [tuple(map(int, s.split(","))) for s in doc["csv"].splitlines()]
    require(len(counts) == 14 and all(i == n for i, (n, _, _) in enumerate(counts, 1)), "marker order")
    for _, high, low in (counts[0], counts[-1]):
        require(high == 0 and 0 < low < 200, "control noise")
    result = {}
    for i, row in enumerate(rows[3:-2]):
        seq = (i//2+run) % len(NAMES)
        name = NAMES[seq]
        variant = (seq+run+i) % 2
        n = plan["cases"]["fresh-"+name]["output"]
        require(row == f"APP {name} {variant} {n}", "wrong subject or output")
        _, high, low = counts[1+i]
        require(1000 < high < 2**62 and 100 < low < 2**62, "short interval")
        result[name, variant] = (high, low, high+low)
    require(len(result) == 12, "missing subject")
    return result


def guests(folder, images, workers):
    plan = schedule()
    require(images and 1 <= workers <= 4, "specify --images and 1 to 4 workers")
    images = images.resolve()
    with TemporaryDirectory() as d:
        tmp = Path(d)
        info = prepare(tmp, plan)
        fw = Path(os.environ.get("QEMU_DATA", "/usr/share/qemu"))

        def collect(item):
            v, run = item
            dest = path(folder, v, run)
            if dest.exists():
                check(load(dest), plan, v, run)
                return
            image = images/v
            require(h(image.read_bytes()) == plan["kernels"][v], "different boot image")
            counter = tmp/f"{v}-{run}.csv"
            cmd = [QEMU, *ARGS, "-L", fw, "-bios", fw/"qboot.rom", "-kernel", image, "-initrd",
                   tmp/"guest.cpio", "-append", CMDLINE+str(run), "-plugin",
                   str(tmp/"counter.so")+",log="+str(counter)]
            p = subprocess.run(cmd, cwd=tmp, capture_output=True, timeout=360)
            doc = dict(plan=h(PLAN.read_bytes()), environment=info, serial=p.stdout.decode("ascii"),
                       rc=p.returncode, errors=p.stderr.decode(), csv=counter.read_text(),
                       image=plan["kernels"][v])
            keep(dest, doc, True)
            check(doc, plan, v, run)
            print(v, run, "passed", flush=True)
        with ThreadPoolExecutor(max_workers=workers) as pool:
            list(pool.map(collect, tasks()))


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("register", "host", "guests"))
    cli.add_argument("--folder", type=Path, default=DEST)
    cli.add_argument("--images", type=Path)
    cli.add_argument("--workers", type=int, default=1)
    cli.add_argument("--cpu", type=int)
    args = cli.parse_args()
    if args.action == "register":
        register()
    elif args.action == "host":
        host(args.folder, args.cpu)
    else:
        guests(args.folder, args.images, args.workers)
