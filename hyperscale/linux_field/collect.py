"""Boot the recorded Linux workloads in disposable single-CPU QEMU guests."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


SYSTEM = Path(__file__).resolve().parents[2] / "kernel-system"
PAIRS = 8


def collect(build, runtime, dest, scratch, workers):
    runner = SYSTEM / "tools/run.py"
    image = SYSTEM / "builds" / build / "bzImage"
    target = dest / build
    target.mkdir(parents=True, exist_ok=False)

    def boot(number):
        with tempfile.TemporaryDirectory(prefix="lens-guest-", dir=scratch) as tmp:
            subprocess.run([sys.executable, "-B", str(runner), str(image), str(runtime),
                            tmp, "measure", "--timeout", "1200"], check=True)
            # Discard temporary disk overlays. Preserve the original observations.
            output = target / f"{number:02d}"
            output.mkdir()
            for name in ("serial.txt", "counters.csv", "trial.json"):
                shutil.copyfile(Path(tmp) / name, output / name)
            print(f"Recorded {build} group {number}", flush=True)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(boot, range(1, PAIRS + 1)))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("build", choices=["base", "tuned"])
    cli.add_argument("runtime", type=Path)
    cli.add_argument("dest", type=Path)
    cli.add_argument("--scratch", type=Path, help="directory for temporary guest disks")
    cli.add_argument("--workers", type=int, choices=range(1, 5), default=4)
    collect(**vars(cli.parse_args()))
