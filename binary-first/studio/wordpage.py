"""Bind a prompt editor to the learned rows inside the native word writer."""

from argparse import ArgumentParser
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
WORDS = HERE.parent/"words"
LANES = HERE.parent/"lanes"
BATCH = HERE.parent/"batch"
CHECK = HERE.parent/"check"
sys.path.insert(0, str(CHECK))
sys.path.insert(0, str(BATCH))
sys.path.insert(0, str(WORDS))
sys.path.insert(0, str(LANES))
import emit  # noqa: E402
import machine  # noqa: E402
import packager  # noqa: E402
import checker  # noqa: E402


def build():
    writer, model = emit.build()
    if writer != (WORDS/"proof-words").read_bytes() or model != json.loads((WORDS/"model.json").read_bytes()):
        raise ValueError("Different Linux writer")
    vector = machine.build()
    if (vector != (LANES/"proof-lanes").read_bytes() or
            machine.record(vector) != json.loads((LANES/"model.json").read_bytes())):
        raise ValueError("Different vector writer")
    batch = packager.build()
    if (batch != (BATCH/"proof-batch").read_bytes() or
            packager.proof(batch) != json.loads((BATCH/"model.json").read_bytes())):
        raise ValueError("Different batch writer")
    check = checker.build()
    if check != (CHECK/"proof-check").read_bytes():
        raise ValueError("Different batch checker")
    data = {"elf": b64encode(writer).decode(), "digest": sha256(writer).hexdigest(),
            "check": {"elf": b64encode(check).decode(), "digest": sha256(check).hexdigest()},
            "batch": {"elf": b64encode(batch).decode(), "digest": sha256(batch).hexdigest(),
                      "example": (BATCH/"example.txt").read_text("ascii")},
            "table": emit.TABLE-emit.BASE, "stride": emit.STRIDE,
            "prefix": emit.CONST-emit.BASE, "lanes": {
                "elf": b64encode(vector).decode(), "digest": sha256(vector).hexdigest(),
                "table": machine.TABLE-emit.BASE, "stride": machine.STRIDE,
                "prefix": machine.VECTOR-emit.BASE}}
    template = (HERE/"wordpage.html.in").read_text()
    for key, value in (("@@ELF@@", json.dumps(data, separators=(",", ":"))),
                       ("@@PROGRAM@@", "".join((HERE/k).read_text() for k in
                                              ("words.js","lanes.js","expected.js"))),
                       ("@@SCREEN@@", (HERE/"wordpage.js").read_text()+(HERE/"collection.js").read_text())):
        if "</script" in value or template.count(key) != 1:
            raise ValueError("Invalid template")
        template = template.replace(key, value)
    return template.encode()


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=HERE/"Word-Writer.html")
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    html = build()
    if args.verify:
        if args.out.read_bytes() != html:
            raise ValueError("Page differs")
    else:
        with args.out.open("xb") as dest:
            dest.write(html)
    print(len(html), sha256(html).hexdigest())
