"""Post-hoc reconciliation of the dual counter diagnostic with the normal serial reader."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from . import markers
from ..unseen.design import fingerprint, require
from ..unseen.records import PANELS, digest, read, reference, unpack, validate, write_or_verify


REPORT = Path(__file__).parent/"results/line-endings.json"


def reconcile(raw, normal, expected):
    require(normal["checks"] == expected and raw["checks"].keys() == expected.keys(),
            "different application contract")
    require(all(raw["checks"][k] == v+"\r" for k, v in expected.items()),
            "a difference other than one trailing carriage return")
    require({**raw, "checks": normal["checks"]} == normal, "non-contract change")
    return len(expected)


def run(verify=True):
    root = markers.ROOT
    original = markers.score(root)
    locked = read(root/"results.json")
    result = {}
    for case in markers.schedule():
        path = markers.path(root, case)
        prior = locked["records"][path.name]
        require(prior["original_problem"] == "changed application result" and
                prior["streams_match"] and not prior["complete_agreement"] and
                prior["sha256"] == digest(path), "not the registered parsing discrepancy")
        files = unpack(path.read_bytes(), case, markers.FILES)
        log = files["serial.txt"]
        suite = case["panel"]
        names = ["noop", *PANELS[suite]]
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            serial = folder/"serial.txt"
            serial.write_bytes(log)
            (folder/"counters.csv").write_bytes(files["counters.csv"])
            raw = validate(log.decode("utf-8"), names, "measure", folder)
            normalized = validate(serial.read_text(encoding="utf-8"), names, "measure", folder)
            require(serial.read_bytes() == log, "serial bytes changed")
        changed = reconcile(raw, normalized, reference(suite)["checks"])
        result[path.name] = {"checks": changed, "trial_sha256": prior["sha256"],
                             "crlf": log.count(b"\r\n"), "intervals": prior["intervals"],
                             "parsed_trial": fingerprint(normalized)}
    totals = {"replayed_guests": len(result), "contract_values": sum(x["checks"] for x in result.values()),
              "intervals": sum(x["intervals"] for x in result.values()),
              "registered_complete_agreements": original["complete_agreements"],
              "changed_measurements": 0, "new_guests": 0, "production_authorized": False}
    write_or_verify(REPORT, {"original_result_sha256": digest(root/"results.json"),
                             "summary": totals, "replay": result}, verify)
    return totals


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify", action="store_true")
    print("Post-hoc serial reconciliation", run(cli.parse_args().verify))
