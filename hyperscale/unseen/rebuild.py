"""Check that returning to clean sources reproduces the pre-series outputs."""

import argparse
from pathlib import Path

from . import build
from .design import DATA, RELEASES, require
from .records import digest, read, write_or_verify
from ..transport import design as transport
from ..forward import design as forward
from ..crossseries import design as crossseries
from ..workloads import design as workloads


COHORTS = {cohort.RELEASE: cohort for cohort in (transport, forward, crossseries, workloads)}


def check(work, release, jobs, dest):
    folder = dest/"builds"/release
    original = read(folder/"reference.json")
    options = COHORTS[release].PARAMETERS if release in COHORTS else {}
    src = work/("linux-"+release)
    obj = work/"objects"
    require(all(digest(src/k) == h for k, h in original["originals"].items()),
            "modified sources remain")
    image = obj/"arch/x86/boot/bzImage"
    last = list(options.get("recipes", build.ALL))[-1]
    require(digest(image) == read(folder/(last+".json"))["binary"]["image"],
            "expected last image of complete series")
    build.compile_kernel(work, "return-to-stock", jobs, release,
                         config_for=options.get("config_for", build.config_bytes))
    files = {**original["modules"], "vmlinux": original["debug_elf"],
             "arch/x86/boot/bzImage": original["binary"]["image"]}
    actual = {name: digest(obj/name) for name in files}
    differences = sorted(k for k in files if actual[k] != files[k])
    report = {"release": release, "last": last, "first_record": digest(folder/"reference.json"),
              "last_record": digest(folder/(last+".json")), "after_return": actual,
              "differences": differences}
    write_or_verify(dest/("return-to-stock-"+release+".json"), report)
    require(not differences, "return to reference differs: " + ", ".join(differences))
    repeated = build.attest(work, release, "reference", original["originals"], **options)
    require(original == repeated, "repeated reference metadata differs")
    print("Exact return to reference", release, len(files), "artifacts")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("work", type=Path)
    cli.add_argument("--release", choices=(*RELEASES, *COHORTS), required=True)
    cli.add_argument("--jobs", type=int, choices=range(1, 65), default=2)
    cli.add_argument("--dest", type=Path)
    args = cli.parse_args()
    check(args.work.resolve(), args.release, args.jobs,
          args.dest or (COHORTS[args.release].DATA if args.release in COHORTS else DATA))
