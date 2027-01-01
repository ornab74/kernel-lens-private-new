"""Compile the study's Linux kernels in a dedicated, disposable directory."""

import argparse
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time

from .design import ALL, DATA, FILES, LAB, RELEASES, require
from ..linux_field.extract import image_record

CONFIG = "73b7233912bb339939cd3b9f83beb7c58558495019bab58bdd66285ff8a8264a"
STAMP = dict(KBUILD_BUILD_TIMESTAMP="2026-12-24 00:00:00 UTC", KBUILD_BUILD_USER="lab",
             KBUILD_BUILD_HOST="offline", KBUILD_BUILD_VERSION="1")


def digest(path):
    with Path(path).open("rb") as f:
        return file_digest(f, "sha256").hexdigest()


def config_bytes(release):
    raw = (LAB / "config/linux.config").read_bytes()
    require(sha256(raw).hexdigest() == CONFIG, "unexpected study configuration")
    return raw.replace(b"6.12.123 Kernel Configuration", release.encode() + b" Kernel Configuration")


def compile_kernel(work, name, jobs, release, *, config_for=config_bytes):
    src = work / ("linux-" + release)
    obj = work / "objects"
    config = obj / ".config"
    require(config.read_bytes() == config_for(release), "unexpected input configuration")
    env = dict(os.environ, **STAMP, LC_ALL="C", TMPDIR=str(work / "tmp"))
    cmd = ["make", "-C", str(src), "O=" + str(obj), "ARCH=x86_64", f"-j{jobs}",
           "bzImage", "modules"]
    log = work / f"{name}.log"
    start = time.monotonic()
    with log.open("wb") as f:
        run = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, env=env)
    if run.returncode:
        print(log.read_text(errors="replace")[-2500:], flush=True)
        run.check_returncode()
    require(config.read_bytes() == config_for(release), "configuration changed during build")
    require((obj / "include/config/kernel.release").read_text().strip() == release,
            "unexpected kernel release")
    image = obj / "arch/x86/boot/bzImage"
    print(name, digest(image), round(time.monotonic()-start, 2), "seconds",
          shutil.disk_usage(work).free // 2**20, "MiB free", flush=True)
    return image


def prepare(work, archive, jobs, release, *, config_for=config_bytes, sources=RELEASES):
    require(digest(archive) == sources[release], "unexpected source archive")
    work.mkdir(exist_ok=False)
    (work / "tmp").mkdir()
    (work / "objects").mkdir()
    (work / "images").mkdir()
    subprocess.run(["tar", "--no-same-owner", "-xJf", archive, "-C", work], check=True)
    (work / "objects/.config").write_bytes(config_for(release))
    print("Release extracted", flush=True)
    image = compile_kernel(work, "reference", jobs, release, config_for=config_for)
    shutil.copyfile(image, work / "images/reference")
    print("Reference ready", flush=True)


def attest(work, release, name, before, *, config_for=config_bytes, sources=RELEASES, recipes=ALL):
    """Cross-check the compressed boot image against the just-linked ELF."""
    src, obj = work / ("linux-" + release), work / "objects"
    image = work / "images" / name
    elf = obj / "vmlinux"
    require(digest(obj / "arch/x86/boot/bzImage") == digest(image), "stale boot image")
    require((obj / ".config").read_bytes() == config_for(release), "configuration mismatch")
    notes = subprocess.check_output(["readelf", "-n", elf], text=True)
    ids = re.findall(r"Build ID: ([0-9a-f]+)", notes)
    require(len(ids) == 1, "missing or ambiguous ELF build ID")
    with tempfile.TemporaryDirectory(dir=work / "tmp") as temp:
        text = Path(temp) / "text"
        subprocess.run(["objcopy", "-O", "binary", "--only-section=.text", elf, text], check=True)
        meta = dict(build_id=ids[0], image=digest(image), image_bytes=image.stat().st_size,
                    text=digest(text), text_bytes=text.stat().st_size)
    binary = image_record(image, meta)
    binary["image_bytes"] = image.stat().st_size
    after = {path: digest(src / path) for path in before}
    changed = {p: value for p, value in after.items() if value != before[p]}
    require(set(changed) == {FILES[k] for k in recipes[name]}, "incomplete source change")
    modules = {str(p.relative_to(obj)): digest(p) for p in sorted(obj.rglob("*.ko"))}
    require(modules, "missing modules")
    return {"release": release, "source": sources[release], "config": digest(obj / ".config"),
            "compiler": (obj / "include/generated/compile.h").read_text().splitlines()[-1],
            "components": list(recipes[name]), "originals": before, "changed": changed,
            "patches": {key: digest(LAB / "patches" / (key + ".patch")) for key in recipes[name]},
            "binary": binary, "modules": modules, "debug_elf": digest(elf)}


def stage(originals, work):
    """Apply each existing performance edit to its own disposable source copy."""
    content = {}
    for key, path in FILES.items():
        with tempfile.TemporaryDirectory(dir=work / "tmp") as temp:
            dst = Path(temp) / path
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(originals[path])
            subprocess.run(["patch", "-p1", "--silent", "--batch", "--forward", "-F0",
                            "-i", LAB / "patches" / (key + ".patch")], cwd=temp, check=True)
            content[key] = dst.read_bytes()
            require(content[key] != originals[path], "patch did not change the intended file")
    return content


def materialize(work, release, jobs, dest, *, config_for=config_bytes, sources=RELEASES, recipes=ALL):
    """Use only the study's private source tree. Never install the kernel."""
    src = work / ("linux-" + release)
    originals = {p: (src / p).read_bytes() for p in sorted(set(FILES.values()))}
    before = {p: sha256(raw).hexdigest() for p, raw in originals.items()}
    staged = stage(originals, work)
    folder = dest / "builds" / release
    folder.mkdir(parents=True, exist_ok=True)
    known = [json.loads(p.read_text()) for p in (LAB / "builds").glob("*/build.json")]
    texts = {row["text"] for row in known}
    current = dict(originals)
    try:
        for name, recipe in recipes.items():
            target = work / "images" / name
            if name != "reference":
                desired = {**originals, **{FILES[c]: staged[c] for c in recipe}}
                for path, data in desired.items():
                    if current[path] != data:
                        require((src / path).read_bytes() == current[path], "unexpected tree edit")
                        (src / path).write_bytes(data)
                        current[path] = data
                image = compile_kernel(work, name, jobs, release, config_for=config_for)
                shutil.copyfile(image, target)
            info = attest(work, release, name, before, config_for=config_for, sources=sources,
                          recipes=recipes)
            marker = info["binary"]["text"]
            require(name == "reference" or marker not in texts, f"repeated .text for {name}")
            texts.add(marker)
            record = folder / (name + ".json")
            if record.exists():
                require(json.loads(record.read_text()) == info, f"rebuild mismatch for {name}")
            else:
                with record.open("x") as f:
                    json.dump(info, f, indent=2, sort_keys=True)
                    f.write("\n")
    finally:
        for path, raw in originals.items():
            if current[path] != raw and (src / path).read_bytes() == current[path]:
                (src / path).write_bytes(raw)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("work", type=Path)
    cli.add_argument("archive", type=Path, nargs="?", help="omit after --prepare-only")
    cli.add_argument("--release", choices=RELEASES, default="6.12.123")
    cli.add_argument("--prepare-only", action="store_true")
    cli.add_argument("--dest", type=Path, default=DATA)
    cli.add_argument("--jobs", type=int, choices=range(1, 65), default=4)
    args = cli.parse_args()
    if args.archive:
        prepare(args.work.resolve(), args.archive.resolve(), args.jobs, args.release)
    if not args.prepare_only:
        materialize(args.work.resolve(), args.release, args.jobs, args.dest)
