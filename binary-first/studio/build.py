"""Bundle the trained network, finite instruction table and three fixed ELF layouts offline."""

import argparse
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
LAB = HERE.parent/"lab"
sys.path.insert(0, str(LAB))

import pixels  # noqa: E402
import portable  # noqa: E402
import raster  # noqa: E402


def encode(raw):
    return b64encode(raw).decode("ascii")


def build():
    model = (LAB/"results/model.f32").read_bytes()
    checksum = sha256(model).hexdigest()
    record = json.loads((LAB/"results/training.json").read_bytes())
    if record["weights_sha256"] != checksum:
        raise ValueError("Incorrect model")
    heads = {}
    for arch in ("x86_64", "aarch64", "riscv64"):
        template = portable.emit(arch, pixels.DOMAIN)[:-256]
        heads[arch] = {"size": len(template), "prefix": encode(template.rstrip(b"\0"))}
    data = {"weights": encode(model), "sha256": checksum, "widths": record["widths"],
            "sample": encode((LAB/"results/channel.zlib").read_bytes()),
            "layouts": heads, "scalar": encode(raster.scalar(())[:-1]),
            "ops": [{"name": op.name, "hex": op.code.hex(), "curve": encode(op.response),
                     "c": op.expression} for op in pixels.OPS]}
    html = (HERE/"studio.html.in").read_text()
    for key, value in (("@@DATA@@", json.dumps(data, separators=(",", ":"))),
                       ("@@ENGINE@@", (HERE/"engine.js").read_text()),
                       ("@@UI@@", (HERE/"studio.js").read_text())):
        if html.count(key) != 1 or "</script" in value:
            raise ValueError("Incorrect template token")
        html = html.replace(key, value)
    return html.encode()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=HERE/"Proof-Studio.html")
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    content = build()
    if args.verify:
        if args.out.read_bytes() != content:
            raise ValueError("Different studio build")
    else:
        with args.out.open("xb") as dest:
            dest.write(content)
    print(args.out.name, len(content), sha256(content).hexdigest())
