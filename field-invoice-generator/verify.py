"""Run one frozen layout regression against a specified bundled build."""
import argparse
import base64
from pathlib import Path
import tempfile
import zlib

import numpy as np

from generator import load, save, digits, hit, bag, INPUT
from layout import Reference, build, invoice_batch, measurements, digest
from prepare import PROPERTY


def frozen_mask(case, env):
    if case.get("format_version") != 1 or case.get("status") != "ready" or case.get("property") != PROPERTY:
        raise ValueError("Only a preflighted complete invoice case may be run")
    p = env.verify(case["profile_id"])
    if (case["profile"] != p or case["cairo"] != env.cairo or
        case["font_sha256"] != env.meta["fonts"][p["family"]]["sha256"] or
        case["archive_sha256"] != env.meta["archive_sha256"]):
        raise ValueError("Observation scope changed")
    digits(case["amount"])
    if case["amount"] != case["proposals"][-1]["amount"] or bag(case["amount"]) in load(INPUT / "seen_bags.json"):
        raise ValueError("Test identity changed")
    decoder = zlib.decompressobj()
    raw = decoder.decompress(base64.b64decode(case["expected_zlib_base64"], validate=True), 8001)
    if (len(raw) != 8000 or not decoder.eof or decoder.unused_data or
        digest(raw) != case["expected_alpha_sha256"]):
        raise ValueError("Invalid frozen mask")
    expected = np.frombuffer(raw, np.uint8).reshape(40, 200)
    if not np.array_equal(measurements(expected), case["observed"]) or not hit(case["observed"], case["target"]):
        raise ValueError("Expected image no longer matches the requested scope")
    return expected


def check(case, version, env=None):
    env = env if env is not None else Reference()
    expected = frozen_mask(case, env)
    with tempfile.TemporaryDirectory() as tmp:
        exe = build(Path(tmp), version)
        observed = invoice_batch(exe, case["profile"], [case["amount"]])[0]
        executable = digest(exe.read_bytes())
    different = expected != observed
    cols = np.flatnonzero(different.any(axis=0))
    outcome = dict(variant=version, amount=case["amount"], profile=case["profile"],
                   executable_sha256=executable, expected_alpha_sha256=digest(expected.tobytes()),
                   actual_alpha_sha256=digest(observed.tobytes()), changed_pixels=int(different.sum()),
                   first_changed_column=int(cols[0]) if len(cols) else None,
                   last_changed_column=int(cols[-1]) if len(cols) else None,
                   reference_right_px=int(measurements(expected)[0]),
                   actual_right_px=int(measurements(observed)[0]) if observed.any() else None,
                   result="FAIL" if different.any() else "PASS", candidate_renders=1,
                   original_exact_cases_answered=0)
    return outcome, observed


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("case", type=Path)
    p.add_argument("version", choices=("draft", "revision", "archive"))
    p.add_argument("--record", type=Path)
    a = p.parse_args()
    if a.record and a.record.exists():
        p.error("Choose an unused filename to keep existing results frozen")
    result, observed = check(load(a.case), a.version)
    result["test_file_sha256"] = digest(a.case.read_bytes())
    if a.record:
        save(a.record, result)
    print(result["result"], a.version, result["amount"], "changed alpha pixels", result["changed_pixels"])
    if result["result"] != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
