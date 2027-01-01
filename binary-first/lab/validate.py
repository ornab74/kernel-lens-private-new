"""Run native images against the held-out functions. Retain deterministic batch receipts."""

import argparse
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import zlib

from backward import index
import factory
import learn
from pixels import DOMAIN, require, split
from proof import verify_process
import raster


HERE = Path(__file__).resolve().parent
FACTORY = HERE/"proof-factory"
FRAME = HERE/"results"/"channel.zlib"
SCREENSHOT = HERE.parent/"hello-proof.png"
SPECIAL = (0, 1, 2, 15, 16, 17, 31, 32, 33, 255, 256, 257, 4095, 4096, 4097,
           4111, 4112, 4113, 8191, 8192, 8193)


def sample(test):
    return sorted(test, key=lambda y: sha256(y).digest())[:32]


def fixture(verify):
    # Decode the existing GUI capture without rescaling, resampling or saving a new image.
    rgb = subprocess.check_output(["convert", SCREENSHOT, "-depth", "8", "rgb:-"], timeout=30)
    require(len(rgb) == 760*570*3, "different screenshot dimensions")
    green = rgb[1::3]
    if verify or FRAME.exists():
        require(zlib.decompress(FRAME.read_bytes()) == green, "different source raster")
    else:
        learn.publish(FRAME, zlib.compress(green, 9))
    return green


def create_luts(batch):
    require(FACTORY.read_bytes() == factory.IMAGE, "wrong table writer")
    data = b"".join(batch)
    r = subprocess.run([FACTORY], input=data, capture_output=True, check=True, timeout=15)
    require(len(r.stdout) == len(batch)*factory.RECORD and not r.stderr, "factory output mismatch")
    return [r.stdout[i:i+factory.RECORD] for i in range(0, len(r.stdout), factory.RECORD)]


def run(verify):
    params, model = learn.load()
    frame = fixture(verify)
    test = list(split()[1])
    examples = set(sample(test))
    logits = learn.predict(params, test)
    detector = index()
    records = []
    pixels = executed = raster_cases = edge_cases = 0
    with TemporaryDirectory() as tmp:
        app = Path(tmp)/"filter"
        for start in range(0, len(test), 256):
            group = test[start:start+256]
            tables = create_luts(group)
            receipt = sha256()
            for j, (y, lut) in enumerate(zip(group, tables, strict=True)):
                require(lut == raster.lookup(y), "different generated data page")
                seq, _, _ = detector.solve(y, logits[start+j])
                require(seq is not None, "missing arithmetic solution")
                receipt.update(y)
                for raw in (raster.scalar(seq), raster.vector(seq), lut):
                    app.write_bytes(raw)
                    app.chmod(0o700)
                    is_sample = y in examples
                    count = verify_process(app, y, frame if is_sample else b"")
                    pixels += count
                    executed += 1
                    receipt.update(sha256(raw).digest())
                    if is_sample:
                        raster_cases += 1
                        for size in SPECIAL:
                            data = (DOMAIN*33)[:size]
                            out = subprocess.run([app], input=data, capture_output=True, timeout=10)
                            require(out.returncode == 0 and not out.stderr and out.stdout == data.translate(y),
                                    "buffer-edge mismatch")
                            pixels += size
                            edge_cases += 1
            records.append({"first": start, "tasks": len(group), "digest": receipt.hexdigest()})
            if len(records) % 5 == 0 or len(group) < 256:
                print(start+len(group), "tasks verified,", executed, "programs", flush=True)
    stats = {"task_count": len(test), "programs": executed, "raster_runs": raster_cases,
             "edge_runs": edge_cases, "filter_processes": executed+edge_cases,
             "factory_processes": len(records), "total_pixel_outputs_checked": pixels}
    report = {"counts": stats, "boundary_lengths": list(SPECIAL), "batch_order": "learn.split test order",
              "weights_sha256": model["weights_sha256"], "screenshot_sha256": learn.digest(SCREENSHOT.read_bytes()),
              "green_channel_sha256": learn.digest(frame), "batches": records,
              "code": {name: learn.digest((HERE/name).read_bytes()) for name in
                       ("pixels.py", "learn.py", "raster.py", "factory.py", "proof.py",
                        "backward.py", "validate.py", "proof-factory")}}
    learn.publish(learn.DATA/"native.json", report, verify)
    print(stats)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    run(**vars(parser.parse_args()))
