"""Package the literal neural ELF and a JavaScript reader for its read-only matrices."""

from argparse import ArgumentParser
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
LAB = HERE.parent/"lab"
sys.path.insert(0, str(LAB))

import brain  # noqa: E402
import direct  # noqa: E402
from pixels import OPS  # noqa: E402


def build():
    raw = brain.PROGRAM.read_bytes()
    if raw != brain.build():
        raise ValueError("Different generator")
    events = [("First raw success", (LAB/"example/response.u8").read_bytes())]
    events.extend((name.replace("-", " ").capitalize(), direct.literal(name)[1])
                  for name in direct.CASES)
    data = {"elf": b64encode(raw).decode(), "digest": sha256(raw).hexdigest(),
            "offset": {k: v-brain.BASE for k, v in brain.constants()[1].items()},
            "names": [op.name for op in OPS], "tasks": [(k, list(y)) for k, y in events]}
    template = (HERE/"bitpage.html.in").read_text()
    for tag, text in (("@@MODEL@@", json.dumps(data, separators=(",", ":"))),
                      ("@@GRAPH@@", (HERE/"readbrain.js").read_text()),
                      ("@@VIEW@@", (HERE/"bitpage.js").read_text())):
        if "</script" in text or template.count(tag) != 1:
            raise ValueError("Invalid template")
        template = template.replace(tag, text)
    return template.encode()


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=HERE/"Bit-Writer.html")
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    page = build()
    if args.verify:
        if args.out.read_bytes() != page:
            raise ValueError("Page differs")
    else:
        with args.out.open("xb") as target:
            target.write(page)
    print(args.out.name, len(page), sha256(page).hexdigest())
