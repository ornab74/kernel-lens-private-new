"""Verify the ordering of the published forecast and raw evidence commits."""

import argparse
from collections import defaultdict
from pathlib import Path
import re
import subprocess

from .crossseries import design as cross
from .forward import design as forward
from .measurement import markers
from .repeatability import study as repeats
from .shadow import drill
from .transport import design as second
from .unseen import design as first, quality
from .unseen.design import require
from .unseen.records import PANELS, path_for, read, write_or_verify
from .workloads import design as workloads


ROOT = Path(__file__).resolve().parent
BASE = ROOT.parent
REPORT = ROOT/"timeline.json"


def git(*args):
    return subprocess.check_output(["git", "-C", str(BASE), *args], text=True)


def history():
    require(git("rev-parse", "--is-shallow-repository").strip() == "false",
            "timeline verification needs complete Git history")
    log = git("log", "--first-parent", "--reverse", "--format=@%H", "--name-status",
              "--no-renames", "--", "hyperscale")
    order, changes = [], defaultdict(list)
    for line in log.splitlines():
        if line.startswith("@"):
            require(re.fullmatch(r"@[0-9a-f]{40}", line), "unrecognized revision")
            order.append(line[1:])
        elif line:
            kind, path = line.split("\t", 1)
            changes[path].append((len(order)-1, kind))
    return order, changes


def immutable(changes, path):
    require(len(changes.get(path, ())) == 1 and changes[path][0][1] == "A",
            "missing or revised evidence "+path)
    return changes[path][0][0]


def phase(order, changes, registration, lock, required, samples, result):
    """Compare graph positions only. Local dates are not a trusted time source."""
    plan = immutable(changes, registration)
    sealed = immutable(changes, lock)
    outcome = immutable(changes, result)
    require(plan < sealed and all(immutable(changes, f) <= sealed for f in required),
            "plan or inputs missing when forecasts were published")
    observed = [immutable(changes, f) for f in samples]
    require(len(samples) == len(set(samples)) and sealed < min(observed) <= max(observed) <= outcome,
            "forecast did not precede observations or results appeared early")
    return {"plan": order[plan], "lock": order[sealed], "first_observation": order[min(observed)],
            "last_observation": order[max(observed)], "result": order[outcome],
            "observations": len(samples)}


def inspect():
    order, changes = history()
    report = {}
    prior = None
    dirs = ("unseen", "transport", "forward", "crossseries", "workloads")
    for module, name in zip((first, second, forward, cross, workloads), dirs, strict=True):
        path = Path("hyperscale")/name
        root = path/"evidence"
        prefix = str(root)+"/"
        plan = str(path/"PLAN.md")
        lock = prefix+("cold-lock.json" if module is cross else "lock.json")
        result = prefix+"results.json"
        sealed = immutable(changes, lock)
        if prior:
            require(immutable(changes, prior) < sealed, "upstream result published late")
        prior = result
        inputs = [prefix+f for f in (("cold.json", "learner.json", "cold.pyz", "cold-reader.json")
                                     if module is cross else ("forecasts.json",))]
        releases = first.RELEASES if module is first else (module.RELEASE,)
        for v in releases:
            images = prefix+f"images-{v}.json"
            build_keys = [prefix+f"builds/{v}/{k}.json" for k in module.ALL]
            trials, checks = [], []
            if module is workloads:
                trials.extend(str(path_for(root, r)) for r in module.schedule())
                inputs.extend([prefix+f for f in ("setup.json", "learner.json",
                                                  "workloads.pyz", "workloads-reader.json")])
                inputs.append(str(path/"runtime.json"))
            else:
                for p in PANELS:
                    allocated = first.schedule(v, p) if module is first else module.schedule(p)
                    trials.extend(str(path_for(root, r)) for r in allocated)
            for case in quality.assignments(v, module.ALL):
                if module not in (cross, workloads) or case["build"] != "reference":
                    checks.append(str(quality.location(root, case)))
            if module is first:
                # The predictions apply to recipes on both releases. Image registries
                # were allowed later, before the first measurement of each cohort.
                require(immutable(changes, images) < min(immutable(changes, f) for f in trials+checks)
                        and all(immutable(changes, f) <= immutable(changes, images) for f in build_keys),
                        "late boot image seal")
                inputs.extend((prefix+"model.json", prefix+"bands.json"))
            else:
                inputs.extend([images, *build_keys])
            report[v] = {"image_seal": order[immutable(changes, images)]}
            if module is cross:
                anchor = [str(path_for(root, r)) for p in PANELS for r in module.schedule(p, True)]
                update = prefix+"update-lock.json"
                report[v]["calibration"] = phase(order, changes, plan, lock, inputs, anchor, update)
                lock = update
                inputs = [prefix+f for f in ("updated.json", "updated.pyz", "updated-reader.json")]
            report[v]["evaluation"] = phase(order, changes, plan, lock, inputs, trials+checks, result)
    prefix = "hyperscale/shadow/exercise/"
    registered = prefix+"lock.json"
    # The registration document also received usage instructions before the drill.
    document = "hyperscale/shadow/DRILL.md"
    require(changes[document][0][1] == "A" and changes[document][-1][0] < immutable(changes, registered),
            "registration changed after drill")
    trace = dict(changes)
    trace[document] = [changes[document][0]]
    report["monitor"] = phase(order, trace, document, registered,
                              ["hyperscale/shadow/lens.pyz", "hyperscale/shadow/lens.json"],
                              [str(path_for(Path(prefix), r)) for pair in drill.pairs() for r in pair],
                              prefix+"results.json")
    original = "hyperscale/unseen/evidence/"
    counted = "hyperscale/measurement/evidence/"
    report["parallel_counting"] = phase(
        order, changes, "hyperscale/measurement/MARKERS.md", counted+"lock.json", [],
        [str(markers.path(Path(counted), r)) for r in markers.schedule()], counted+"results.json")
    repeated = "hyperscale/repeatability/evidence/"
    registration = "hyperscale/repeatability/PLAN.md"
    report["boot_repetition"] = phase(order, changes, registration, repeated+"lock.json",
                                      [],
                                      [str(repeats.path(Path(repeated), r)) for r in repeats.schedule()],
                                      repeated+"results.json")
    require(immutable(changes, original+"quality/6.12.123/digits-bf-audit.json.gz") <
            immutable(changes, registration), "diagnostic should follow the index event")
    saved = immutable(changes, original+"pre-retry-6.12.123-applications.json")
    require(saved < immutable(changes, original+"trials/6.12.123/applications/04-4-pair-sv.json.gz"),
            "recovery appeared before checkpoint")
    plan = immutable(changes, "hyperscale/decisions/SYNTHESIS.md")
    implementation = immutable(changes, "hyperscale/decisions/synthesis.py")
    derived = immutable(changes, "hyperscale/decisions/results/synthesis.json")
    require(max(plan, implementation) < immutable(changes, original+"results.json")
            and immutable(changes, prior) < derived, "secondary analysis published out of order")
    report["synthesis"] = {"plan": order[plan], "code": order[implementation], "result": order[derived]}
    proof = [f"hyperscale/{d}/evidence/" for d in dirs]+[prefix, repeated, counted]
    files = [f for f in changes if f.startswith(tuple(proof))]
    checkpoints = {}
    for f in files:
        position = immutable(changes, f)
        if "/checkpoints/" in f:
            path = f.split("checkpoints/", 1)[0]
            doc = read(BASE/f)
            require(all(immutable(changes, path+k) <= position
                        for k in (*doc["completed"], *doc["rejected"])) and
                    all(immutable(changes, path+k) > position for k in doc["open"]),
                    "retry violates the checkpoint order")
            checkpoints[f] = order[position]
    return {"schema": 1, "evidence_files_added_once": len(files),
            "pre_retry": order[saved], "checkpoints": checkpoints, "stages": report}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    receipt = inspect()
    write_or_verify(REPORT, receipt, args.verify)
    print("Verified first-parent publication order and", receipt["evidence_files_added_once"],
          "files added once")
