"""Run the signed-off in-guest integration check or replay the serial records."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from evidence import keep, load
from guest_images import BASE, BASE_HASH, VERSIONS
from kernel_run import MASK, QEMU
from language import require
from support import h, hashes, store
from .guest import HOME, INPUT, OPTIONS, OUT, PLAN, prepare

RESULTS = HOME/"results.json"


def check(record, protocol, version, pilot=False):
    log = record["serial"]
    require(record["rc"] == 0 and not record["stderr"] and
            record["image"] == (BASE_HASH if pilot else protocol["images"][version]), "guest identity")
    require(not any(t.lower() in log.lower() for t in ("BUG:", "Oops:", "WARNING:", "panic",
                                                        "GUEST_FAILED", "MEASUREMENT_FAILURE")), "guest failure")
    events = [s for s in log.splitlines() if MASK.match(s)]
    expected = [f"GUEST {version}", "CHECK unprivileged 65534 65534", "MARK start", "CHECK invalid 2 0"]
    names = ["first", "bad-prompt"]
    for j in protocol["jobs"]:
        name = j["name"]
        expected.append(f'CHECK created {name} {j["size"]} {j["image"]}')
        names.append("create-"+name)
        if name == "find":
            expected.append("CHECK seccomp 2 6")
        if name == "gate":
            expected.append("GATE 16384 5734 locked")
            names.append("route")
        else:
            expected.append(f'APP {name} {j["count"]} {j["output"]}')
            names.append("run-"+name)
    expected.extend(["MARK finish", "GUEST_OK"])
    names.append("last")
    require(events == expected, "unexpected serial checks "+str(events[:5]))
    rows = [tuple(map(int, line.split(","))) for line in record["csv"].splitlines()]
    require(len(rows) == len(names) == 19, "interval count")
    values = {}
    for n, (key, line) in enumerate(zip(names, rows, strict=True), 1):
        i, high, low = line
        require(i == n, "interval sequence")
        if key in ("first", "last"):
            require(high == 0 and 0 < low < 200, "empty control")
        else:
            require(high > 1000 and low > 100, "short interval")
        values[key] = {"kernel": high, "user": low}
    return values


def identity(plan):
    # The compiler version and static library can change the supervisor
    # on a new host. The remaining original inventory must be identical.
    return dict(plan, inventory={k: v for k, v in plan["inventory"].items() if k != "init"})


def execute(tmp, plan, env, folder, image, v, pilot):
    destination = folder/(v+".json.gz")
    require(not destination.exists(), "use a fresh observation directory")
    checksum = h(image.read_bytes())
    require(checksum == (BASE_HASH if pilot else plan["images"][v]), "image identity")
    fw = Path(os.environ.get("QEMU_DATA", "/usr/share/qemu"))
    csv = tmp/(v+".csv")
    cmd = [QEMU, *OPTIONS, "-L", fw, "-bios", fw/"qboot.rom", "-kernel", image,
           "-initrd", tmp/"guest.cpio", "-plugin", str(tmp/"counter.so")+",log="+str(csv)]
    p = subprocess.run(cmd, cwd=tmp, capture_output=True, timeout=360)
    record = dict(rc=p.returncode, serial=p.stdout.decode("ascii", errors="replace"),
                  stderr=p.stderr.decode(errors="replace"), csv=csv.read_text() if csv.exists() else "",
                  image=checksum, environment=env, inventory=plan["inventory"], pilot=pilot,
                  protocol=None if pilot else h(PLAN.read_bytes()))
    keep(destination, record, True)
    try:
        check(record, plan, v, pilot)
    except ValueError:
        print(record["serial"][-1750:], record["stderr"][-600:], flush=True)
        raise
    print(v, "validated eight generated files and seven worker outputs", flush=True)


def run(action, folder, images, workers):
    with TemporaryDirectory() as d:
        tmp = Path(d)
        plan, env = prepare(tmp)
        if action == "pilot":
            require(folder != OUT, "use --folder for a pilot")
            execute(tmp, plan, env, folder, BASE, "6.12.123", True)
            return
        if action == "register":
            store(PLAN, plan, True)
            print("Registered", h(PLAN.read_bytes()), plan["executables"])
            return
        require(images is not None and 1 <= workers <= 3, "images and workers")
        saved = json.loads(PLAN.read_bytes())
        require(identity(plan) == identity(saved), "guest protocol drift")
        if folder == OUT:
            require(plan == saved, "use a new folder when the supervisor build differs")

        def boot(v):
            execute(tmp, plan, env, folder, (images/v).resolve(), v, False)

        with ThreadPoolExecutor(max_workers=workers) as pool:
            list(pool.map(boot, VERSIONS))


def replay(folder=OUT, output=RESULTS, create=False):
    protocol = json.loads(PLAN.read_bytes())
    require(protocol["input"] == hashes(*INPUT) and protocol["options"] == OPTIONS and
            protocol["executables"] == ["init", "tables", "writer"] and protocol["excluded"] == 8,
            "initial protocol")
    require({p.name for p in folder.glob("*.json.gz")} == {v+".json.gz" for v in VERSIONS}, "guest panel")
    values, observations = {}, {}
    env = None
    for v in VERSIONS:
        path = folder/(v+".json.gz")
        record = load(path)
        require(not record["pilot"] and record["protocol"] == h(PLAN.read_bytes()), "wrong protocol")
        inventory = record["inventory"]
        require(identity(dict(protocol, inventory=inventory)) == identity(protocol), "input inventory")
        require(record["environment"]["tools"]["init"] == inventory["init"]["sha256"] and
                inventory["init"]["mode"] == "0o100755", "supervisor identity")
        if folder == OUT:
            require(inventory == protocol["inventory"], "archived supervisor changed")
        if env is None:
            env = record["environment"]
        require(record["environment"] == env, "environment changed")
        values[v] = check(record, protocol, v)
        observations[v] = h(path.read_bytes())
    boots = len(values)
    summary = dict(boots=boots, controls=2*boots, intervals=19*boots, predictions=8*boots,
                   rejected_prompts=boots, worker_outputs=7*boots, matched_policy_decisions=16384*boots,
                   retained_records=5734*boots, seccomp_permitted=2*boots, seccomp_denied=6*boots)
    doc = dict(schedule=h(PLAN.read_bytes()), environment=env, observations=observations,
               checks=summary, counts=values)
    store(output, doc, create)
    print("In-guest generation", summary)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("pilot", "register", "guests", "report", "verify"))
    cli.add_argument("--folder", type=Path, default=OUT)
    cli.add_argument("--output", type=Path, default=RESULTS)
    cli.add_argument("--images", type=Path)
    cli.add_argument("--workers", type=int, default=1)
    args = cli.parse_args()
    if args.action in ("report", "verify"):
        replay(args.folder, args.output, args.action == "report")
    else:
        run(args.action, args.folder, args.images, args.workers)
