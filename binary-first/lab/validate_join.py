"""Compare the five-probe native writer with the independent backward solver."""

from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from struct import unpack_from
import subprocess
from tempfile import TemporaryDirectory

import backward
import depth
import join
import learn
from pixels import DOMAIN, require, split
from proof import verify_process
import raster


def build_check(image):
    require(image == join.build(), "wrong native writer")
    db = backward.index()
    for u in DOMAIN:
        start = join.BUCKETS-join.CONST+4096+u*join.WIDTH
        values = unpack_from("<257H637H", image, start)
        bounds, order = values[:257], values[257:]
        require(bounds[0] == 0 and bounds[-1] == join.ROWS, "incomplete row")
        for v in DOMAIN:
            bucket = order[bounds[v]:bounds[v+1]]
            require(bucket == tuple(backward.members(db.preimage[u][v])), "different suffix bucket")


def run(verify):
    image = join.PROGRAM.read_bytes()
    build_check(image)
    for request in (b"", DOMAIN[:7], DOMAIN[:-1], DOMAIN+b"?", DOMAIN*2):
        r = subprocess.run([join.PROGRAM], input=request, capture_output=True, timeout=10)
        require(r.returncode == 1 and not r.stdout and not r.stderr, "malformed length accepted")
    detector = backward.index()
    train, test = split()
    five, _ = depth.targets()
    patterns = [bytes([i, 255-i])*128 for i in DOMAIN]
    summary, recorded = {}, {}
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/"tone"
        for name, group in [("held", test), ("training", train), ("depth5", five),
                            ("alternating", patterns)]:
            records, outputs = [], 0
            h = sha256()
            arithmetic = name in ("held", "training")
            for n, y in enumerate(group, 1):
                if arithmetic:
                    seq, _, _ = detector.solve(y)
                    require(seq is not None, "reachable synthesis missed")
                    expected = raster.scalar(seq)
                else:
                    expected = raster.lookup(y)
                r = subprocess.run([join.PROGRAM], input=y, capture_output=True, check=True,
                                   env={}, timeout=15)
                require(r.stdout == expected and not r.stderr, f"wrong emission at {name} {n}")
                h.update(y+sha256(r.stdout).digest())
                path.write_bytes(r.stdout)
                path.chmod(0o700)
                outputs += verify_process(path, y)
                if n % 1024 == 0 or n == len(group):
                    records.append({"through": n, "prefix_sha256": h.hexdigest()})
                if n % 8192 == 0 or n == len(group):
                    print(name, n, "written and executed", flush=True)
            recorded[name] = records
            summary[name] = {"programs": len(group), "outputs_checked": outputs,
                             "form": "arithmetic" if arithmetic else "lookup"}
    result = {"program_sha256": learn.digest(image), "file_bytes": len(image),
              "entry_bytes": len(join.instructions()), "index_bytes": join.WIDTH*256,
              "groups": summary, "batches": recorded, "invalid_lengths": 5, "buckets_checked": 65536,
              "code": {f: learn.digest((learn.HERE/f).read_bytes()) for f in
                       ("join.py", "JOIN.md", "validate_join.py", "brain.py", "pixels.py", "raster.py",
                        "backward.py", "proof.py", "depth.py")}}
    learn.publish(learn.DATA/"join.json", result, verify)
    print(summary)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    run(**vars(parser.parse_args()))
