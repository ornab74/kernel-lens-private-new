"""Build, seal, pack, verify and restore the second challenge cohort."""

import argparse
import os
from pathlib import Path
import shutil
import tarfile

from ..unseen import archive, build, images, protocol
from ..unseen.design import require
from ..unseen.records import read
from .design import ALL, DATA, PARAMETERS, RELEASE, SOURCES, config


def same_tree(work, source):
    """Check the entire tree extracted for the olddefconfig comparison."""
    require(build.digest(source) == SOURCES[RELEASE], "different source archive")
    root = work / ("linux-"+RELEASE)
    require(root.is_dir() and not root.is_symlink(), "invalid source tree")
    remaining = {str(p.relative_to(work)) for p in root.rglob("*")} | {root.name}
    with tarfile.open(source, "r|xz") as tar:
        for m in tar:
            require(m.name in remaining, "missing or duplicate source entry")
            remaining.remove(m.name)
            p = work / m.name
            if m.issym():
                require(p.is_symlink() and os.readlink(p) == m.linkname, "different symlink")
            elif m.isdir():
                require(p.is_dir() and not p.is_symlink(), "different directory")
            else:
                # Unprivileged tar respects umask for group and other bits.
                require(m.isfile() and p.is_file() and not p.is_symlink()
                        and (p.stat().st_mode & 0o100) == (m.mode & 0o100)
                        and tar.extractfile(m).read() == p.read_bytes(),
                        f"changed source file {m.name}")
    require(not remaining, "extra sources in preflight tree")


def prepare(work, source, jobs):
    if work.exists():
        same_tree(work, source)
        require(not (work / "images/reference").exists(), "use an empty image folder")
        image = build.compile_kernel(work, "reference", jobs, RELEASE, config_for=config)
        shutil.copyfile(image, work / "images/reference")
    else:
        build.prepare(work, source, jobs, RELEASE, config_for=config, sources=SOURCES)


def publish(checkout, source, folder, dest):
    additions = []
    if source:
        additions.append((f"downloads/linux-field/linux-{RELEASE}.tar.xz", source,
                          SOURCES[RELEASE], "field-source"))
    if folder:
        index = read(dest / f"deltas-{RELEASE}.json")
        require(index.keys() == ALL.keys(), "missing artifacts")
        for name, entry in index.items():
            additions.append((f"downloads/linux-field/{RELEASE}/{name}.bsdiff",
                              folder / (name+".bsdiff"), entry["delta"], "field-"+RELEASE))
    require(additions, "no archive inputs")
    archive.stage(checkout.resolve(), additions)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=("prepare", "compile", "seal", "check", "export",
                                      "verify", "restore", "stage"))
    cli.add_argument("--work", type=Path)
    cli.add_argument("--source", type=Path)
    cli.add_argument("--images", type=Path)
    cli.add_argument("--folder", type=Path, help="directory for or with image deltas")
    cli.add_argument("--name", choices=ALL)
    cli.add_argument("--dest", type=Path, default=DATA)
    cli.add_argument("--checkout", type=Path)
    cli.add_argument("--jobs", type=int, choices=range(1, 65), default=4)
    args = cli.parse_args()
    if args.mode in ("compile", "prepare"):
        if not args.work or not (args.source or args.mode == "compile"):
            cli.error("provide --work and a --source for preparation")
        directory = args.work.resolve()
        if args.source:
            prepare(directory, args.source.resolve(), args.jobs)
        if args.mode == "compile":
            build.materialize(directory, RELEASE, args.jobs, args.dest, **PARAMETERS)
    elif args.mode == "stage":
        if not args.checkout:
            cli.error("specify the separate artifacts checkout")
        publish(args.checkout, args.source, args.folder, args.dest)
    elif args.mode in ("seal", "check"):
        keys = protocol.seal(args.dest, RELEASE, args.mode == "check", **PARAMETERS)
        print("Checked", len(keys), "images")
    else:
        if not args.folder or (args.mode != "verify" and not args.images):
            cli.error("specify --folder and (for export and restore) --images")
        if args.mode == "export" and args.name:
            cli.error("export includes all images")
        images.process(args.mode, args.folder, args.images, RELEASE, args.name,
                       args.dest, recipes=ALL)
