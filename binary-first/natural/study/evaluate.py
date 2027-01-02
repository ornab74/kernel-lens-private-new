"""Score the entire frozen collection natively. Only then recover and rebuild solved applications."""
from argparse import ArgumentParser
from collections import Counter
import gzip
import json
from pathlib import Path
from subprocess import TimeoutExpired
from tempfile import TemporaryDirectory

from blocks import native
from check import build, generated, run
from machine import evaluate
from program import display
from reader import describe, decode
from recover import recover
from shared import ROOT, check, encode, filehash, read_program, record, save, sha
from .collect import ARCHIVE, HERE, PLAN, load, panel
from .validate import contracts, receipt

OUTPUT = HERE/"autonomous"
PROGRAMS = ROOT/"generated"


def store(path, detail, summary, create):
    raw = encode(detail)
    gz = path.with_suffix(".json.gz")
    if create and not gz.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        save(gz, gzip.compress(raw, mtime=0))
    check(gzip.decompress(gz.read_bytes()) == raw, "detailed observations differ")
    summary["observations_sha256"] = sha(raw)
    record(path, encode(summary), create)


def base(row):
    model = row["model"]
    return dict(step=row["index"], visible=row["outcome"]["status"], payload=model["payload"],
                completion_tokens=model["usage"]["completion_tokens"], finish=model["finish"],
                model_ns=model["elapsed_ns"], check_ns=row["outcome"]["check_ns"])


def observe(path, data, truth):
    try:
        got = run(path, data, timeout=10)
    except TimeoutExpired:
        return {"ok": False, "error": "timeout"}
    except ValueError as error:
        return {"ok": False, "error": str(error)}
    return dict(ok=got == truth, actual=receipt(got))


def trial(row, data):
    state = base(row)
    state.update(assigned=len(data), ran=0, passed=0, solved=False)
    observations = {}
    if state["visible"] not in ("MATCH", "MISMATCH"):
        return state, observations, None
    _, raw = generated(native(row["model"]["text"]))
    check(describe(raw) == row["outcome"]["image"], "different native image")
    with TemporaryDirectory() as temp:
        path = Path(temp)/"native"
        save(path, raw, True)
        for label, stdin, expected in data:
            obs = observe(path, stdin, expected)
            observations[label] = obs
            if not obs["ok"] and "failure" not in state:
                state.update(failure=dict(label=label, expected=receipt(expected), **obs))
    state.update(ran=len(observations), passed=sum(o["ok"] for o in observations.values()),
                 image=describe(raw))
    state["solved"] = state["visible"] == "MATCH" and state["passed"] == state["assigned"]
    return state, observations, raw


def summarize(answers):
    summary = {}
    for group in ("original", "paraphrase", "negative"):
        batch = [q for q in answers.values() if q["group"] == group]
        result = {}
        for label, ix in (("first", 0), ("final", -1)):
            phase = [q["attempts"][ix] for q in batch]
            r = dict(requests=len(batch), solved=sum(a["solved"] for a in phase),
                     decisions=dict(Counter(a["visible"] for a in phase)))
            if group != "negative":
                r.update(proposals=sum("image" in a for a in phase),
                         visible_pass_only=sum(a["visible"] == "MATCH" and not a["solved"] for a in phase),
                         assigned=sum(a["assigned"] for a in phase), executed=sum(a["ran"] for a in phase),
                         passed=sum(a["passed"] for a in phase))
            result[label] = r
        result["attempts"] = sum(len(q["attempts"]) for q in batch)
        summary[group] = result
    return summary


def assess(archive, output, programs, create=False):
    answers, detail = {}, {}
    history = load(archive)
    for name, group, target, request in panel():
        states, observations = [], []
        data = list(contracts(target)) if group != "negative" else []
        for row in history[name]:
            if group == "negative":
                obs, state = {}, base(row)
                state["solved"] = state["visible"] == target
            else:
                state, obs, raw = trial(row, data)
                if state["solved"]:
                    check(row is history[name][-1], "kept generating after success")
                    dest = programs/name
                    _, stdin, expected = data[0]
                    for key, file in (("app", raw), ("request.txt", (request+"\n").encode()),
                                      ("input", stdin), ("expected", expected[1])):
                        record(dest/key, file, create)
                    if create:
                        (dest/"app").chmod(0o700)
                    check((dest/"app").stat().st_mode & 0o100, "application is not executable")
            states.append(state)
            observations.append(obs)
        answers[name] = dict(group=group, target=target, attempts=states)
        detail[name] = observations
        print(name, " ".join(s["visible"] for s in states), "solved", states[-1]["solved"], flush=True)
    expected_dirs = {k for k, v in answers.items() if v["group"] != "negative" and v["attempts"][-1]["solved"]}
    actual_dirs = {p.name for p in programs.iterdir() if p.is_dir()} if programs.exists() else set()
    check(expected_dirs == actual_dirs, "unexpected application directory")
    summary = dict(schedule=filehash(PLAN), collection=filehash(archive/"collection.json"),
                   groups=summarize(answers), answers=answers)
    store(output/"native.json", detail, summary, create)
    print(json.dumps(summary["groups"], indent=2))


def rebuild(archive, output, programs, create=False):
    path = output/"native.json"
    report = json.loads(path.read_bytes())
    check(report["collection"] == filehash(archive/"collection.json"), "wrong native records")
    details = gzip.decompress((output/"native.json.gz").read_bytes())
    check(report["observations_sha256"] == sha(details), "native evidence")
    native_cases = json.loads(details)
    rows, counts, detail = {}, Counter(), {}
    for name, answer in report["answers"].items():
        state = answer["attempts"][-1]
        if answer["group"] == "negative" or not state["solved"]:
            continue
        dest = programs/name
        elf = read_program(dest/"app")
        check(describe(elf) == state["image"] and state["ran"] == state["assigned"] == state["passed"], name)
        # The lifting step receives the executable alone. It never parses the model reply.
        plan = decode(elf)
        source = recover(elf)
        record(dest/"recovered.c", source, create)
        record(dest/"operations.txt", display(plan).encode(), create)
        comparisons = {}
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            for cc in ("gcc", "tcc"):
                build(cc, source, folder/cc)
            for label, data, expected in contracts(answer["target"]):
                results = {}
                observation = native_cases[name][-1][label]
                check(observation == dict(actual=receipt(expected), ok=True), name+" "+label)
                if label != "workload":
                    results["reference"] = evaluate(plan, data, budget=20_000_000)
                for cc in ("gcc", "tcc"):
                    results[cc] = run(folder/cc, data, timeout=10)
                for method, got in results.items():
                    check(got == expected, (name, method, label, receipt(got), receipt(expected)))
                    counts[method] += 1
                comparisons[label] = {key: receipt(got) for key, got in results.items()}
        check(len(comparisons) == state["assigned"], "coverage")
        rows[name] = dict(image=sha(elf), source=sha(source), cases=len(comparisons))
        detail[name] = comparisons
        print(name, "GCC and TinyCC", len(comparisons), "cases", flush=True)
    store(output/"rebuild.json", detail, dict(native=filehash(path), applications=rows, checks=dict(counts)), create)
    print(len(rows), "successful translations", dict(counts))


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=["native", "rebuild"])
    cli.add_argument("--create", action="store_true")
    cli.add_argument("--archive", type=Path, default=ARCHIVE)
    cli.add_argument("--output", type=Path, default=OUTPUT)
    cli.add_argument("--programs", type=Path, default=PROGRAMS)
    opts = vars(cli.parse_args())
    phase = opts.pop("phase")
    (assess if phase == "native" else rebuild)(**opts)


if __name__ == "__main__":
    main()
