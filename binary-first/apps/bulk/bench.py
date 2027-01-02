"""Register and run the paired confined-writer study inside Linux and on native tmpfs."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from itertools import permutations
import json
import os
from pathlib import Path
from random import Random
import subprocess
from tempfile import TemporaryDirectory

from boot.guest import archive
from chain import prompt
from evidence import keep
from guest_images import BASE, BASE_HASH, VERSIONS
from kernel_prep import BASE_FLAGS, COUNT_SOURCE, LAB
from kernel_run import ARGS, CMDLINE, MASK, QEMU, tools
from language import POLICY, ROOT, require
from policy import restrict
from support import binary, h, hashes, store
from table.reader import MODES
from wire import PAGE
from .validate import records
from .write import HOME, WRITER, infer, readback

SEED = 1928431
PLAN = HOME/"schedule.json"
OUT = HOME/"observations"
INPUT = ("bulk/PLAN.md", "bulk/bench.py", "bulk/results.py", "bulk/measure.c", "bulk/proof-batch",
         "bulk/validation.json", "bulk/validate.py", "bulk/model.json", "bulk/write.py",
         "table/queries.json.gz", "table/recovery.json.gz", "table/panel.py", "table/reader.py",
         "boot/guest.py", "kernel/measure.c", "kernel_run.py", "kernel_prep.py", "guest_images.py",
         "wide/schedule.json", "policy.py", "chain.py", "chain_cases.py", "support.py", "evidence.py")
ORDERS = list(permutations((1, 16, 256)))


def fixtures():
    all_cases = records()
    rng = Random(SEED)
    chosen = []
    for mode in MODES:
        pool = [i for i, ((_, spec, _, _), _, _) in enumerate(all_cases) if spec[2] == mode]
        chosen.extend(rng.sample(pool, 48 if mode in MODES[:4] else 32))
    rng.shuffle(chosen)
    requests, digests, workload = [], [], []
    for pos in chosen:
        (_, spec, _, _), row, _ = all_cases[pos]
        text = prompt(*spec)
        require(h(text) == row[1], "prompt changed")
        requests.append(text+b"\n")
        digests.append(bytes.fromhex(row[3]))
        workload.append(pos)
    payload = b"".join(requests)
    programs = [blob for _, blob in readback(payload, infer(payload))]
    require([h(x) for x in programs] == [d.hex() for d in digests] and len(set(programs)) == 256,
            "panel changed")
    writer = WRITER.read_bytes()
    require(writer[PAGE+POLICY:PAGE+POLICY+120] == restrict(), "wrong startup filter")
    return {"writer": writer, "requests": payload, "digests": b"".join(digests),
            "worker.cbpf": restrict()}, workload, programs


def compile_supervisor(tmp, guest):
    env = {k: v for k, v in os.environ.items() if k not in ("C_INCLUDE_PATH", "LIBRARY_PATH")}
    opts = ["-DGUEST", "-Wl,--section-start=.work_marker=0x26000000"] if guest else []
    name = "init" if guest else "measure"
    subprocess.run([*BASE_FLAGS, *opts, "-static", "-no-pie", HOME/"measure.c", "-o", tmp/name,
                    "-lcrypto"], env=env, check=True)
    require(b"INTERP" not in subprocess.check_output(["readelf", "-lW", tmp/name]), "linkage")
    if guest:
        require(b"0000000026000000 T boundary\n" in subprocess.check_output(["nm", tmp/name]), "marker")
        prefix = Path(os.environ.get("GLIB_ROOT", "/"))
        header = LAB/"vendor/qemu-plugin.h"
        subprocess.run([*BASE_FLAGS, "-fPIC", "-shared", "-fvisibility=hidden", "-I"+str(header.parent),
                        "-I"+str(prefix/"usr/include/glib-2.0"),
                        "-I"+str(prefix/"usr/lib/x86_64-linux-gnu/glib-2.0/include"),
                        COUNT_SOURCE, "-o", tmp/"counter.so"], check=True, env=env)


def prepare(tmp, guest):
    files, workload, programs = fixtures()
    compile_supervisor(tmp, guest)
    if guest:
        files["init"] = (tmp/"init").read_bytes()
        raw, index = archive(files)
        require(not any(image in raw for image in programs), "target already in initramfs")
        (tmp/"guest.cpio").write_bytes(raw)
    else:
        _, index = archive(files)
        for name, raw in files.items():
            if name == "writer":
                binary(tmp/name, raw)
            else:
                (tmp/name).write_bytes(raw)
    prior = json.loads((ROOT/"wide/schedule.json").read_bytes())
    require(h(COUNT_SOURCE.read_bytes()) == prior["counter"] and
            h((LAB/"vendor/qemu-plugin.h").read_bytes()) == prior["header"], "different counter")
    plan = dict(input=hashes(*INPUT), images=prior["kernels"], header=prior["header"], counter=prior["counter"],
                seed=SEED, positions=workload, inventory=index, orders=[list(o) for o in ORDERS],
                shift={v: i for i, v in enumerate(VERSIONS)}, rounds=6, warm=6, host=36, options=ARGS,
                cmdline=CMDLINE, bootstrap=dict(draws=20000, block=6, seed=102143))
    return plan, tools(tmp, guest)


def identity(plan):
    return dict(plan, inventory={k: v for k, v in plan["inventory"].items() if k != "init"})


def check(record, plan, version, pilot=False):
    guest = version != "host"
    serial = record["serial"]
    require(record["rc"] == 0 and not record["stderr"] and record["pilot"] == pilot, "completion")
    require(record["version"] == version and
            record["protocol"] == (None if pilot else h(PLAN.read_bytes())), "study identity")
    require(not any(s.lower() in serial.lower() for s in
                    ("BUG:", "Oops:", "WARNING:", "panic", "MEASUREMENT_FAILURE", "GUEST_FAILED")), "failure")
    require(identity(dict(plan, inventory=record["inventory"])) == identity(plan), "inventory")
    n = plan["shift"].get(version, 0)
    lines = [s for s in serial.splitlines() if s.startswith("BATCH ") or MASK.match(s)]
    if guest:
        require(record["image"] == (BASE_HASH if pilot else plan["images"][version]), "kernel image")
        require(record["environment"]["tools"]["init"] == record["inventory"]["init"]["sha256"] and
                record["inventory"]["init"]["mode"] == "0o100755", "supervisor")
        require(lines[:4] == [f"GUEST {version} {n}", "CHECK unprivileged 65534 65534", "CHECK seccomp 2 6",
                              "MARK start"] and lines[-2:] == ["MARK finish", "GUEST_OK"], "guest transcript")
        lines = lines[4:-2]
        counts = [tuple(map(int, row.split(","))) for row in record["csv"].splitlines()]
        require(len(counts) == 38 and [i for i, _, _ in counts] == list(range(1, 39)), "counter sequence")
        for _, high, low in counts[0], counts[-1]:
            require(high == 0 and 0 < low < 200, "empty control")
        rows = iter(counts[1:-1])
    else:
        require(record["image"] is None and not record["csv"] and len(record["environment"]["cpu"]) == 1
                and record["environment"]["fs"] == "tmpfs", "host")
        require(lines[0] == "CHECK seccomp 2 6" and lines[-1] == "HOST_OK", "host transcript")
        lines = lines[1:-1]
    rounds = plan["rounds"] if guest else plan["warm"]+plan["host"]
    require(len(lines) == 3*rounds, "run count")
    measurements = []
    for r in range(rounds):
        run = {}
        for j, size in enumerate(plan["orders"][(r+n) % 6]):
            fields = lines[r*3+j].split()
            require(fields[0] == "BATCH" and list(map(int, fields[1:5])) == [r, size, 256//size, 256], "order")
            gen, export = map(int, fields[5:])
            if guest:
                require(gen == export == 0, "unexpected clock")
                values = {}
                for stage in ("generate", "verify"):
                    _, high, low = next(rows)
                    require(high > 1000 and low > 100, "truncated interval")
                    values[stage] = dict(kernel=high, user=low, combined=high+low)
            else:
                require(gen > 0 and export > 0, "nonpositive times")
                values = dict(generate={"ns": gen}, verify={"ns": export})
            values["total"] = {k: v+values["verify"][k] for k, v in values["generate"].items()}
            run[size] = values
        measurements.append(run)
    return measurements


def execute(tmp, plan, env, folder, version, image=None, pilot=False):
    target = folder/(version+".json.gz")
    require(not target.exists(), "use a fresh folder")
    checksum = None
    csv = tmp/(version+".csv")
    if image is None:
        cmd = [tmp/"measure"]
    else:
        checksum = h(image.read_bytes())
        require(checksum == (BASE_HASH if pilot else plan["images"][version]), "wrong kernel")
        fw = Path(os.environ.get("QEMU_DATA", "/usr/share/qemu"))
        cmd = [QEMU, *ARGS, "-L", fw, "-bios", fw/"qboot.rom", "-kernel", image,
               "-initrd", tmp/"guest.cpio", "-append", CMDLINE+str(plan["shift"][version]),
               "-plugin", str(tmp/"counter.so")+",log="+str(csv)]
    p = subprocess.run(cmd, cwd=tmp, capture_output=True, timeout=600)
    doc = dict(version=version, image=checksum, environment=env, inventory=plan["inventory"], pilot=pilot,
               rc=p.returncode, serial=p.stdout.decode("ascii", errors="replace"),
               stderr=p.stderr.decode(errors="replace"), csv=csv.read_text() if csv.exists() else "",
               protocol=None if pilot else h(PLAN.read_bytes()))
    keep(target, doc, True)
    try:
        values = check(doc, plan, version, pilot)
    except ValueError:
        print(doc["serial"][-1100:], doc["stderr"][-320:], flush=True)
        raise
    print(version, len(values)*3, "groups of 256 verified", flush=True)


def main(action, images=None, folder=OUT, workers=1, cpu=None):
    guest = action != "host"
    if not guest:
        os.sched_setaffinity(0, {cpu if cpu is not None else max(os.sched_getaffinity(0))})
    with TemporaryDirectory() as d:
        tmp = Path(d)
        plan, env = prepare(tmp, guest)
        if action == "pilot":
            require(folder != OUT, "pilot requires a separate --folder")
            execute(tmp, plan, env, folder, "6.12.123", BASE, True)
            return
        if action == "register":
            store(PLAN, plan, True)
            print("Registered", h(PLAN.read_bytes()))
            return
        frozen = json.loads(PLAN.read_bytes())
        require(identity(plan) == identity(frozen), "protocol changed")
        if not guest:
            env["fs"] = subprocess.check_output(["stat", "-f", "-c", "%T", tmp], text=True).strip()
            require(env["fs"] == "tmpfs", "select executable tmpfs with TMPDIR")
            execute(tmp, plan, env, folder, "host")
            return
        if folder == OUT:
            require(plan == frozen, "choose a fresh folder for a different supervisor")
        require(images is not None and 1 <= workers <= 3, "images and workers")

        def boot(v):
            execute(tmp, plan, env, folder, v, (images/v).resolve())

        with ThreadPoolExecutor(max_workers=workers) as pool:
            list(pool.map(boot, VERSIONS))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["pilot", "register", "host", "guests"])
    parser.add_argument("--images", type=Path)
    parser.add_argument("--folder", type=Path, default=OUT)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--cpu", type=int)
    main(**vars(parser.parse_args()))
