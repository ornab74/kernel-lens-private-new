"""Replay the held-out pixel functions as ARM64 and RISC-V ELF programs under QEMU."""

import argparse
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import zlib

from backward import index
import learn
from pixels import DOMAIN, require, split
from portable import TARGETS, behavior, emit
from raster import vector
from validate import FRAME, sample


def run(verify):
    commands = {arch: shutil.which("qemu-"+arch) for arch in TARGETS}
    require(all(commands.values()), "install qemu-user or add the two interpreters to PATH")
    builds = {key: {"version": subprocess.check_output([cmd, "--version"], text=True).splitlines()[0],
                    "sha256": learn.digest(Path(cmd).read_bytes())} for key, cmd in commands.items()}
    params, model = learn.load()
    test = list(split()[1])
    scores = learn.predict(params, test)
    samples, frame = set(sample(test)), zlib.decompress(FRAME.read_bytes())
    batch, totals, hashes = [], 0, sha256()
    with TemporaryDirectory() as home:
        subject = Path(home)/"transfer"
        for j, y in enumerate(test, 1):
            seq, _, _ = index().solve(y, scores[j-1])
            original = vector(seq)
            curve = behavior(original)
            require(curve == y, "incorrect initial program")
            raw = DOMAIN*17+bytes(range(j % 256))+(frame if y in samples else b"")
            expected = raw.translate(y)
            for arch, qemu in commands.items():
                program = emit(arch, curve)
                curve = behavior(program)
                require(curve == y, "different architecture response")
                subject.write_bytes(program)
                subject.chmod(0o700)
                trial = subprocess.run([qemu, subject], input=raw, capture_output=True, timeout=20)
                require(trial.returncode == 0 and not trial.stderr and trial.stdout == expected,
                        f"wrong pixel output {arch} task {j}")
                totals += len(trial.stdout)
                hashes.update(sha256(program).digest()+sha256(trial.stdout).digest())
            require(behavior(emit("x86_64", curve)) == y, "round trip failed")
            if j % 512 == 0 or j == len(test):
                batch.append({"through": j, "cumulative_sha256": hashes.hexdigest()})
                print(j, "functions on both targets", flush=True)
    summary = {"functions": len(test), "emulated_processes": len(test)*len(commands),
               "real_raster_runs": len(samples)*len(commands), "pixel_outputs_checked": totals}
    result = {"summary": summary, "interpreters": builds, "batches": batch,
              "source": {name: learn.digest((Path(__file__).parent/name).read_bytes()) for name in
                         ("portable.py", "validate_ports.py", "validate.py", "raster.py", "backward.py")},
              "weights_sha256": model["weights_sha256"]}
    learn.publish(learn.DATA/"portability.json", result, verify)
    print(summary)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify", action="store_true")
    run(**vars(cli.parse_args()))
