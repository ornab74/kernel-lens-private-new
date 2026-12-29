"""Fill a fixed, standalone Python harness from a verified invoice test record."""
import argparse
import json
from pathlib import Path

from generator import ROOT, load
from layout import Reference, digest
from verify import frozen_mask


def export(case):
    ref = Reference()
    frozen_mask(case, ref)
    keys = ("property", "amount", "profile", "font_sha256", "cairo",
            "expected_alpha_sha256", "expected_zlib_base64", "observed", "target", "seed")
    data = {k: case[k] for k in keys}
    data["source_sha256"] = ref.meta["source_sha256"]
    fixture = (ROOT / 'invoice.c').read_bytes()
    if digest(fixture) != data["source_sha256"]:
        raise RuntimeError("Fixture differs from the study")
    template = (ROOT / "check_template.txt").read_text(encoding="utf-8")
    return (template.replace("@INVOICE_SOURCE@", fixture.decode("ascii"))
            .replace("@CASE_DATA@", repr(json.dumps(data, separators=(',', ':')))))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("case", type=Path)
    p.add_argument("destination", type=Path)
    args = p.parse_args()
    src = export(load(args.case))
    with args.destination.open("x", encoding="utf-8") as f:
        f.write(src)
