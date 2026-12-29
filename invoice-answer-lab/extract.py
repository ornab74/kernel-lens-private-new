"""Recreate the bundled fixtures from the preceding, unpacked invoice studies."""

import csv
import json
from pathlib import Path
import sys


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def store(path, records):
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)


def export(intent, confidence, out):
    out.mkdir(parents=True, exist_ok=False)
    source = intent / "frozen"
    config = json.loads((source / "scope.json").read_text())
    prior = {r["case_id"]: r for r in read_csv(confidence / "input/pending.csv")}
    rows = []
    for entry in read_csv(source / "example.csv"):
        case = prior.pop(entry["case_id"])
        assert entry["case_result"] == "PENDING"
        assert (entry["branch_id"], entry["scope"]) == (case["branch"], case["scope"])
        assert int(case["known_setup"]) == int(entry["profile"] != "")
        assert int(case["local"]) == int(entry["stage"] == "local_only")
        rows.append(
            dict(
                case_id=entry["case_id"],
                branch=entry["branch_id"],
                context=entry["scope"],
                local=case["local"],
                profile=entry["profile"],
                amounts=entry["required"],
            )
        )
    assert len(rows) == 8285 and not prior
    store(out / "queue.csv", rows)
    profiles = [
        dict(profile=i, family=r["family"], size_px=r["px"])
        for i, r in enumerate(config["profiles"])
    ]
    store(out / "profiles.csv", profiles)
    store(
        out / "amounts.csv", [dict(code=k, display=s) for k, s in zip("ABCD", config["inputs"])]
    )
    archived = []
    rules = json.loads((confidence / "input/evidence.json").read_text())["rules"]
    for image in read_csv(confidence / "retrospective/image_votes.csv"):
        if image["output"] not in ("right_1", "right_2"):
            continue
        px = int(image["output"][-1])
        mask = int(image["acceptance_mask"])
        # For this renderer the intact position alone distinguishes the candidate
        # maximum at this boundary. This checks the output, never the intent.
        assert all(
            bool(mask & (1 << i)) == (rule["max_right_px"] >= px)
            for i, rule in enumerate(rules)
        )
        archived.append(
            dict(profile=image["profile"], amount=image["amount"], right_px=px, rule_votes=mask)
        )
    assert len(archived) == 192
    store(out / "archived_positions.csv", archived)


if __name__ == "__main__":
    export(*map(Path, sys.argv[1:]))
