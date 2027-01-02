"""Freeze the protocol, collect model answers on a private socket and verify the transcripts."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import platform
import time

from local import SEED, TEMPERATURES, LIMIT, payload
from model import FINGERPRINT, FILES, SERVER, PROGRAM
from session import FINISHED, generate, next_request, screen
from shared import ROOT, check, encode, filehash, record, save, sha
from .fixtures import visible
from .tasks import TASKS, REPHRASED, NEGATIVE

HERE = ROOT/"study"
ARCHIVE = HERE/"observations"
PLAN = HERE/"schedule.json"
N = 4
FILES_USED = """PLAN.md BLOCK_PLAN.md blocks.py check.py direct.py elf.py guide.txt local.py machine.py model.py proof.py
    program.py reader.py recover.py session.py shared.py intervals.json lib/abi.json
    lib/service.bin lib/runtime.c study/PLAN.md study/PROTOCOL.md study/cases.json study/tasks.py
    study/fixtures.py study/references.py study/collect.py""".split()


def panel():
    for name, text in TASKS.items():
        yield name, "original", name, text
    for name, text in REPHRASED.items():
        yield name+"-again", "paraphrase", name, text
    for name, (decision, text) in NEGATIVE.items():
        yield name, "negative", decision, text


def attempts(group):
    return 1 if group == "negative" else 3


def examples_for(group, target):
    return [] if group == "negative" else visible(target)


def spec():
    prompts = []
    for name, group, target, text in panel():
        ex = [dict(stdin=sha(data), code=status, stdout=sha(stdout))
              for data, (status, stdout) in examples_for(group, target)]
        prompts.append(dict(name=name, group=group, target=target, request=text, visible=ex,
                            max_attempts=attempts(group), first_payload=payload(text)[0]["payload"]))
    check(len(set(q["name"] for q in prompts)) == len(prompts) == 26, "incomplete panel")
    return dict(requests=prompts, workers=N, settings=SERVER, artifacts=FILES, binary=PROGRAM,
                fingerprint=FINGERPRINT, temperatures=TEMPERATURES[:3], limit=LIMIT,
                seeds=list(range(SEED, SEED+3)), constrained=False,
                source={name: filehash(ROOT/name) for name in FILES_USED})


def freeze(create=False):
    record(PLAN, encode(spec()), create)
    return filehash(PLAN)


def verify(report, text, index, previous, examples, *, replay=True):
    model, outcome = report["model"], report["outcome"]
    expected, _ = payload(text, next_request(previous, examples), seed=SEED+index,
                          temperature=TEMPERATURES[index], limit=LIMIT)
    check(all(model[k] == v for k,v in expected.items()), "mismatched prompt, feedback or sampling parameters")
    check(model["fingerprint"] == FINGERPRINT and model["engine"] == "local", "different inference engine")
    check(model["elapsed_ns"] > 0 and outcome["check_ns"] > 0, "invalid durations")
    usage = model["usage"]
    check(usage["completion_tokens"]+usage["prompt_tokens"] == usage["total_tokens"] and
          0 <= usage["completion_tokens"] <= LIMIT, "completion size")
    if replay:
        fresh = screen(model["text"], examples)[0]
        fresh["check_ns"] = outcome["check_ns"]
        check(fresh == outcome, "visible replay changed")


def read_rows(folder, name, group, target, text, *, partial=False, replay=True):
    examples = examples_for(group, target)
    rows = []
    for i in range(attempts(group)):
        path = folder/f"{name}-{i+1}.json"
        if not path.exists() and partial:
            break
        row = json.loads(path.read_bytes())
        check(row["name"] == name and row["index"] == i+1 and row["schedule"] == filehash(PLAN),
              "different transcript identity")
        verify(row, text, i, rows, examples, replay=replay)
        rows.append(row)
        if row["outcome"]["status"] in FINISHED:
            break
    return rows


def collect_one(folder, run_id, start, socket, query):
    name, group, target, text = query
    examples = examples_for(group, target)
    prior = read_rows(folder, *query, partial=True)
    entered = time.monotonic_ns()
    print(name, "starting from", len(prior), flush=True)

    def write(i, result):
        now = time.monotonic_ns()
        report = dict(name=name, schedule=filehash(PLAN), index=i+1, invocation=run_id,
                      started_ns=entered-start, since_start_ns=now-start, **result)
        save(folder/f"{name}-{i+1}.json", encode(report))
        out = result["outcome"]
        print(name, i+1, result["model"]["finish"], result["model"]["usage"]["completion_tokens"],
              round(result["model"]["elapsed_ns"]/1e9, 2), out["status"], out.get("message", ""), flush=True)

    generate(text, socket, examples, attempts(group), LIMIT, write, resume=prior)
    return name


def collect(directory, socket):
    freeze()
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    check(not (directory/"collection.json").exists(), "complete archive, choose a new directory")
    previous = [json.loads(path.read_bytes())["invocation"] for path in directory.glob("*.json")]
    run_id = max(previous, default=0)+1
    start = time.monotonic_ns()
    with ThreadPoolExecutor(max_workers=N) as workers:
        jobs = [workers.submit(collect_one, directory, run_id, start, socket, query) for query in panel()]
        completed = [job.result() for job in jobs]
    elapsed = time.monotonic_ns()-start
    data = dict(invocations=run_id, final_invocation_ns=elapsed, completed=completed, schedule=filehash(PLAN),
                machine=platform.machine(), python=platform.python_version(), system=platform.system(),
                records={p.name: filehash(p) for p in sorted(directory.glob("*.json"))})
    save(directory/"collection.json", encode(data))
    print("collection complete", len(data["records"]), "answers")


def load(directory=ARCHIVE, replay=True):
    archive = json.loads((directory/"collection.json").read_bytes())
    check(archive["schedule"] == freeze(), "schedule mismatch")
    results = {}
    expected = set()
    totals = {}
    for query in panel():
        name = query[0]
        entries = read_rows(directory, *query, replay=replay)
        results[name] = entries
        for i, row in enumerate(entries, 1):
            path = directory/f"{name}-{i}.json"
            expected.add(path.name)
            check(filehash(path) == archive["records"][path.name], "changed transcript")
            batch = row["invocation"]
            end = row["since_start_ns"]
            check(1 <= batch <= archive["invocations"] and row["started_ns"] < end, "timeline")
            if batch == archive["invocations"]:
                check(end <= archive["final_invocation_ns"], "overrun")
            status = row["outcome"]["status"]
            totals[status] = totals.get(status,0)+1
    check(expected == set(archive["records"]) == {p.name for p in directory.glob("*.json")} - {"collection.json"},
          "missing or extra answers")
    check(archive["completed"] == list(results), "missing requests or changed order")
    print(len(results), "prompts", len(expected), "answers", totals)
    return results


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("register", "run", "verify", "check"))
    cli.add_argument("--directory", type=Path, default=ARCHIVE)
    cli.add_argument("--socket", type=Path)
    args = cli.parse_args()
    if args.action == "run":
        if not args.socket:
            cli.error("provide --socket")
        collect(args.directory, args.socket)
    elif args.action == "verify":
        load(args.directory)
    else:
        print(freeze(args.action == "register"))


if __name__ == "__main__":
    main()
