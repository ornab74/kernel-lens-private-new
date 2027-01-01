"""Run the learned line reader on original Linux experiment logs without altering evidence."""

from argparse import ArgumentParser
from hashlib import sha256
import io
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from machines import require
import writer


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))

from hyperscale.measurement import markers  # noqa: E402
from hyperscale.transport import design  # noqa: E402
from hyperscale.unseen.design import fingerprint  # noqa: E402
from hyperscale.unseen.records import (PANELS, digest, parse, path_for, read, reference,  # noqa: E402
                                      tag, unpack, validate, write_or_verify)


def original():
    prior = read(markers.ROOT/"results.json")
    require(prior["summary"]["complete_agreements"] == 0, "unexpected registered diagnostic")
    for row in markers.schedule():
        path = markers.path(markers.ROOT, row)
        rec = prior["records"][path.name]
        require(rec["sha256"] == digest(path) and rec["streams_match"] and
                rec["original_problem"] == "changed application result", "wrong diagnostic")
        yield path.name, row, path, unpack(path.read_bytes(), row, markers.FILES)


def transfer():
    # Never open the candidate logs before the complete release has been scored.
    root = design.DATA
    result = read(root/"results.json")
    receipts = read(root/"trial-hashes.json")
    require(len(receipts) == 192 and digest(root/"trial-hashes.json") ==
            result["hashes"]["trial-hashes.json"], "missing transport score")
    seen = set()
    for panel in PANELS:
        for row in design.schedule(panel):
            path = path_for(root, row)
            files = unpack(path.read_bytes(), row)
            identity = tag(parse(files["trial.json"]))
            require(identity not in seen and receipts.get(identity) == digest(path), "wrong guest")
            seen.add(identity)
            yield panel+"/"+path.name, row, path, files
    require(seen == set(receipts), "incomplete transfer set")


def run(study, verify):
    program = HERE/"examples/lines"
    require(program.read_bytes() == writer.sealed("lines")[0], "unexpected line reader")
    history = read(ROOT/"hyperscale/measurement/results/line-endings.json")
    source = original() if study == "markers" else transfer()
    rows = {}
    for label, row, path, files in source:
        raw = files["serial.txt"]
        child = subprocess.run([program], input=raw, capture_output=True, timeout=10, check=True, env={})
        with io.TextIOWrapper(io.BytesIO(raw), encoding="utf-8", newline=None) as normal:
            expected = normal.read().encode()
        require(child.stdout == expected and not child.stderr, "different byte stream")
        panel = row["panel"]
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder/"counters.csv").write_bytes(files["counters.csv"])
            trial = validate(child.stdout.decode(), ["noop", *PANELS[panel]], "measure", folder)
        require(trial["checks"] == reference(panel)["checks"], "different application output")
        if study == "markers":
            require(history["replay"][label]["parsed_trial"] == fingerprint(trial),
                    "different post-hoc reconstruction")
        else:
            published = parse(files["trial.json"])
            require(all(published[k] == v for k, v in trial.items()), "different registered trial")
        rows[label] = {"trial_sha256": digest(path), "input_sha256": sha256(raw).hexdigest(),
                       "output_sha256": sha256(child.stdout).hexdigest(),
                       "input_bytes": len(raw), "output_bytes": len(child.stdout),
                       "crlf": raw.count(b"\r\n"), "checks": len(trial["checks"])}
    require(len(rows) == (16 if study == "markers" else 192), "incomplete replay")
    totals = {k: sum(item[k] for item in rows.values()) for k in ("input_bytes", "output_bytes", "crlf", "checks")}
    report = {"program_sha256": digest(program), "certificate_sha256": digest(HERE/"certificate.json"),
              "reader_sha256": digest(Path(__file__)), "trials": rows, "logs": len(rows), "totals": totals,
              "changed_source_records": 0, "new_measurements": 0}
    write_or_verify(HERE/"results"/(study+".json"), report, verify)
    print(study, len(rows), "logs", totals)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("study", choices=("markers", "transport"))
    parser.add_argument("--verify", action="store_true")
    run(**vars(parser.parse_args()))
