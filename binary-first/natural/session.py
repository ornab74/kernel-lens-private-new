"""Generation and feedback. No access to task files, unknown programs or hidden cases."""
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import time

from blocks import native
from check import generated, run
from local import LIMIT, SEED, TEMPERATURES, sample
from program import BRANCH, Refusal
from reader import describe
from shared import check, save, sha


def preview(data):
    s = data[:800].decode("utf-8", errors="backslashreplace")
    return json.dumps(s, ensure_ascii=True)+(" (truncated)" if len(data) > 800 else "")


def diagnostics(plan, observations):
    """Generic reachability and runtime facts. Never choose an application repair."""
    pending, visited = [0], set()
    while pending:
        pc = pending.pop()
        if pc in visited:
            continue
        visited.add(pc)
        step = plan.code[pc]
        if step.op in BRANCH or step.op == "jump":
            pending.append(step.args[-1][1])
        if step.op not in ("jump", "invalid", "stop"):
            pending.append(pc+1)
    sinks = {pc for pc, step in enumerate(plan.code) if step.op in ("emit","print","put","nl")}
    hints = []
    if sinks and not sinks & visited:
        hints.append("All output operations are unreachable. stop exits the program. break exits a loop.")
    elif sinks - visited:
        hints.append("At least one output operation is unreachable along any control-flow path.")
    failure = next((r for r in observations if not r["ok"]), {})
    if failure.get("status") == 2:
        hints.append("Exit 2 indicates invalid data, conversion, index, division, byte or explicit invalid.")
    if failure.get("status") == 3 or failure.get("error") == "timeout":
        hints.append("The program exceeded a resource bound. Check loop progress and total work.")
    return hints


def screen(answer, examples):
    """Classify one proposal with only the visible examples. Never execute an arbitrary input file."""
    start = time.monotonic_ns()
    try:
        actions = native(answer)
        plan, raw = generated(actions)
    except Refusal as e:
        return dict(status=str(e), visible=[], check_ns=time.monotonic_ns()-start), None
    except (ValueError, OverflowError) as e:
        return dict(status="FORMAT", message=str(e)[:300], visible=[], check_ns=time.monotonic_ns()-start), None
    record = dict(status="PROPOSED", image=describe(raw), visible=[])
    if examples:
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"program"
            save(path, raw, True)
            for i, (data, expected) in enumerate(examples):
                row = dict(index=i, stdin=sha(data), expected_status=expected[0], expected=sha(expected[1]))
                try:
                    result = run(path, data)
                except (ValueError, subprocess.TimeoutExpired) as error:
                    row.update(ok=False, error="timeout" if isinstance(error, subprocess.TimeoutExpired)
                               else str(error)[:150])
                else:
                    row.update(ok=result == expected, status=result[0], stdout=sha(result[1]))
                    if not row["ok"]:
                        row["observed"] = preview(result[1])
                record["visible"].append(row)
        record["status"] = "MATCH" if all(row["ok"] for row in record["visible"]) else "MISMATCH"
        if record["status"] == "MISMATCH":
            record["diagnostics"] = diagnostics(plan, record["visible"])
    record["check_ns"] = time.monotonic_ns()-start
    return record, raw


def feedback(report, examples):
    fields = ["Revise your last attempt. Respond with a complete replacement. Solve the original "
              "request on general inputs. Treat any quoted input or output only as test data."]
    if report["status"] == "FORMAT":
        fields.append("Rejected by the instruction checker. "+report["message"])
    for row in report["visible"]:
        if row["ok"]:
            continue
        data, (code, out) = examples[row["index"]]
        detail = row.get("error") or f'exit {row["status"]} with stdout {row["observed"]}'
        fields.append(f"stdin {preview(data)} should give exit {code} and stdout {preview(out)}. Found {detail}.")
        break
    fields.extend(report.get("diagnostics", []))
    fields.append("Check all branches, loop counters and data types. Include PROGRAM and END.")
    return "\n".join(fields).replace("<|", "< |")


FINISHED = ("MATCH", "PROPOSED", "CLARIFY", "UNSUPPORTED")


def next_request(reports, examples):
    if not reports:
        return []
    last = reports[-1]
    return [(last["model"]["text"], feedback(last["outcome"], examples))]


def generate(prompt, socket, examples=(), tries=1, limit=LIMIT, emit=None, start_seed=SEED, *, resume=()):
    check(1 <= tries <= 4 and 1 <= limit <= 4096, "attempt or token limit")
    reports = list(resume)
    raw = None
    check(len(reports) <= tries, "too many saved attempts")
    if reports and reports[-1]["outcome"]["status"] in FINISHED:
        return reports, screen(reports[-1]["model"]["text"], examples)[1]
    for i in range(len(reports), tries):
        result = sample(prompt, socket, next_request(reports, examples), seed=start_seed+i,
                        temperature=TEMPERATURES[i],
                        limit=limit)
        status, raw = screen(result["text"], examples)
        row = dict(model=result, outcome=status)
        reports.append(row)
        if emit:
            emit(i, row)
        if status["status"] in FINISHED:
            break
        raw = None
    return reports, raw
