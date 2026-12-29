#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Attest the boot image, index ELF function records, and pin each mapped source."""
import argparse
import collections
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess as sp
import tempfile
import time
from provenance import ROOT, RELEASE, ARCHIVE_SHA, digest, write_gz, load_gz, canon, reference_build


def get(*args, data=None):
    return sp.run(args, input=data, capture_output=True, text=True, check=True,
                  errors="replace").stdout


def buildid(elf):
    return re.search(r"Build ID: ([\da-f]+)", get("readelf", "-n", elf))[1]


def text_hash(elf, tmp, prefix=""):
    path = tmp / "text"
    get(prefix+"objcopy", "-O", "binary", "--only-section=.text", elf, path)
    if path.stat().st_size < 1000000:
        raise ValueError("unexpectedly small .text")
    return digest(path), path.stat().st_size


def attest(src, image, elf):
    with tempfile.TemporaryDirectory() as work:
        tmp = Path(work)
        payload = tmp / "payload"
        with payload.open("wb") as f:
            sp.run(["bash", src / "scripts/extract-vmlinux", image], check=True, stdout=f)
        hash1, size = text_hash(elf, tmp)
        identity = buildid(elf)
        if identity != buildid(payload) or (hash1, size) != text_hash(payload, tmp):
            raise ValueError("debug file does not match the kernel")
    return {"build_id": identity, "elf": digest(elf), "image": digest(image),
            "text": hash1, "text_bytes": size, "image_bytes": image.stat().st_size}


def attest_arm(image, elf, prefix="aarch64-linux-gnu-"):
    with tempfile.TemporaryDirectory() as work:
        tmp=Path(work)
        payload=tmp/"Image"
        get(prefix+"objcopy","-O","binary","-R",".note","-R",".note.gnu.build-id",
            "-R",".comment","-S",elf,payload)
        if digest(payload)!=digest(image):
            raise ValueError("raw boot image does not correspond to ELF")
        fingerprint,size=text_hash(elf,tmp,prefix)
    return dict(build_id=buildid(elf),elf=digest(elf),image=digest(image),
                text=fingerprint,text_bytes=size,image_bytes=image.stat().st_size)


def lookup(elf, addresses, section=None, prefix=""):
    if not addresses:
        return []
    args = [prefix+"addr2line", "-a", "-i", "-e", elf]
    if section:
        args += ["-j", section]
    # Resolve the outermost frame, keeping source locations of function entries.
    raw = get(*args, data="".join(a + "\n" for a in addresses))
    rows = re.split(r"^0x[0-9a-f]+\n", raw, flags=re.M)[1:]
    if len(rows) != len(addresses):
        raise ValueError("bad addr2line frame count for " + str(elf))
    return [s.rstrip().splitlines()[-1] if s.strip() else "" for s in rows]


def local_debug_name(path,src,obj,recorded=None):
    """Translate only the two known DWARF roots of a relocated lab build."""
    if not path.is_absolute():
        path=obj/path
    if recorded:
        mapping=list(zip((Path(k) for k in recorded),(src,obj)))
        if len(recorded)!=2 or any(not p.is_absolute() or ".." in p.parts for p,_ in mapping):
            raise ValueError("expected two absolute recorded debug roots")
        if mapping[0][0].is_relative_to(mapping[1][0]) or mapping[1][0].is_relative_to(mapping[0][0]):
            raise ValueError("ambiguous debug roots")
        for original,local in mapping:
            if path.is_relative_to(original):
                path=local/path.relative_to(original)
                break
    path=Path(str(path).replace("/./","/"))
    if ".." in path.parts:
        path=path.resolve()
    return path


def index_symbols(elf, image, src, obj, pinned, prefix="",recorded=None):
    groups = collections.defaultdict(list)
    for row in get(prefix+"objdump", "-t", "-w", elf).splitlines():
        parts = row.split()
        if len(parts) != 6 or parts[2] != "F" or parts[3] == "*UND*":
            continue
        addr, kind, _, section, size, name = parts
        if name.startswith("__pfx_") or not int(size, 16):
            continue
        groups[section if image else None].append((addr, name, int(size, 16), kind))
    for section, rows in groups.items():
        rows.sort()
        lines = lookup(elf, [v[0] for v in rows], section, prefix)
        for (_, name, size, kind), value in zip(rows, lines):
            match = re.match(r"(.+):(\d+)", value)
            file, line = "", 0
            if match and int(match[2]) > 0:
                absolute = local_debug_name(Path(match[1]),src,obj,recorded)
                for directory, label in ((src, ""), (obj, "@build/")):
                    if absolute.is_relative_to(directory):
                        key = label + absolute.relative_to(directory).as_posix()
                        if key in pinned or absolute.is_file():
                            if key not in pinned:
                                pinned[key] = digest(absolute)
                            file, line = key, int(match[2])
                        break
            yield [name, file, line, size, kind, image]


def built_sources(src, obj):
    result = {}
    for folder, dirs, names in __import__("os").walk(obj):
        for name in names:
            if not name.startswith(".") or not name.endswith(".o.cmd"):
                continue
            cmd = Path(folder) / name
            with cmd.open(errors="replace") as f:
                for i in range(10):
                    row = f.readline()
                    if row.startswith("source_"):
                        objname, source = row.strip()[7:].split(" := ", 1)
                        p = Path(source)
                        if ".." in p.parts:
                            p = p.resolve()
                        if p.is_relative_to(src) and (obj / objname).is_file():
                            result[objname] = p.relative_to(src).as_posix()
                        break
    return result


def archive_sources(src, obj, pinned, release, allowed, dest):
    delta = {}
    for path, tag in pinned.items():
        if path in release and release[path][1] == tag:
            continue
        if path not in allowed and not path.startswith("@build/"):
            raise ValueError("unexpected source delta " + path)
        actual = obj / path[7:] if path.startswith("@build/") else src / path
        target = dest / "source" / path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(actual, target)
        if digest(target) != tag:
            raise ValueError("source changed while indexing")
        delta[path] = tag
    return delta


def index(src, obj, dest, changed, config, release_path, arch="x86_64",recorded=None):
    src, obj, dest = src.resolve(), obj.resolve(), dest.resolve()
    dest.mkdir(parents=True, exist_ok=True)
    release = load_gz(release_path)
    if release["sha256"] != ARCHIVE_SHA or digest(config) != digest(obj / ".config"):
        raise ValueError("release or config changed")
    files = release["files"]
    if (dest / "build.json").exists():
        raise FileExistsError(dest)
    prefix = ""
    if arch in ("arm64","riscv64"):
        prefix = "aarch64-linux-gnu-" if arch=="arm64" else "riscv64-linux-gnu-"
        platform = "arm64" if arch=="arm64" else "riscv"
        shutil.copyfile(obj / "arch" / platform / "boot/Image", dest / "Image")
        meta = attest_arm(dest / "Image", obj / "vmlinux",prefix)
        meta.update(arch=arch, boot_file="Image")
    else:
        shutil.copyfile(obj / "arch/x86/boot/bzImage", dest / "bzImage")
        meta = attest(src, dest / "bzImage", obj / "vmlinux")
    print("verified boot image", meta["build_id"], flush=True)
    meta.update(schema=1, release=RELEASE, config=digest(config), release_sha=ARCHIVE_SHA,
                compiler=(obj / "include/generated/compile.h").read_text().splitlines()[-1],
                modules={}, changed=sorted(changed))
    pinned = {p: digest(src / p) for p in changed}
    entries = list(index_symbols(obj / "vmlinux", "", src, obj, pinned,prefix,recorded))
    print(len(entries), "vmlinux functions", flush=True)
    order = obj / "modules.order"
    # The wide instrumented guest deliberately builds bzImage only. It
    # never uses modules and cannot supply module coverage or identities.
    image_only=dest.name in ("broadcov","broadpilot") and config.name==dest.name+".config"
    if image_only:
        if arch!="x86_64" or next(obj.rglob("*.ko"),None) is not None:
            raise ValueError("expected an isolated built-in coverage build")
        meta["scope"]="built-in only"
    if arch=="x86_64" and not image_only and not order.exists():
        raise ValueError("Missing module build order")
    for rel in order.read_text().split() if not image_only and order.exists() else []:
        rel = rel.removesuffix(".o") + ".ko" if rel.endswith(".o") else rel
        mod = obj / rel
        target = dest / "modules" / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        # Unchanged modules in another revision may share storage. Verify
        # byte identity first and never link to a mutable Kbuild output.
        previous = dest.parent / reference_build(dest.name) / "modules" / rel
        shared = False
        if target.exists():
            if digest(target)!=digest(mod):
                raise ValueError("different module in output folder "+rel)
            shared = True
        elif previous!=target and previous.is_file() and previous.stat().st_size==mod.stat().st_size:
            if digest(previous)==digest(mod):
                try:
                    target.hardlink_to(previous)
                    shared=True
                except OSError:
                    pass
        if not shared:
            shutil.copyfile(mod, target)
        meta["modules"][rel] = dict(sha256=digest(target), build_id=buildid(target))
        entries.extend(index_symbols(mod, rel, src, obj, pinned, prefix,recorded))
        if len(meta["modules"]) % 200 == 0:
            print(len(meta["modules"]), "modules indexed", flush=True)
    entries.sort()
    compiled = built_sources(src, obj)
    from deps import collect, capture
    spellings = [] if arch=="x86_64" else None
    ready = collect(src, obj, compiled, files, spellings)
    for p in set(compiled.values()) - set(pinned):
        pinned[p] = digest(src / p)
    for p in changed:
        if p not in ready[0]["paths"] or pinned[p] == files[p][1]:
            raise ValueError("no compiled change for " + p)
    delta = archive_sources(src, obj, pinned, files, set(changed), dest)
    table = dict(symbols=entries, sources=pinned, compiled=compiled)
    meta.update(functions=len(entries), mapped=sum(bool(row[1]) for row in entries),
                mapped_paths=len(set(row[1] for row in entries) - {""}),
                objects=len(compiled), source_versions=len(pinned),
                delta=delta, index_hash=hashlib.sha256(canon(table)).hexdigest())
    write_gz(dest / "index.json.gz", table)
    (dest / "build.json").write_text(json.dumps(meta, sort_keys=True, indent=2) + "\n")
    if dest.parent.name == "builds":
        capture(src, obj, dest, files, ready, spellings)
    print(meta["functions"], "function records,", meta["mapped"], "mapped,",
          meta["objects"], "objects,", len(meta["modules"]), "modules", flush=True)
    return meta


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("src", type=Path)
    ap.add_argument("obj", type=Path)
    ap.add_argument("dest", type=Path)
    ap.add_argument("changed", nargs="*")
    ap.add_argument("--arch", choices=("x86_64","arm64","riscv64"), default="x86_64")
    ap.add_argument("--config", type=Path, default=ROOT / "config/linux.config")
    ap.add_argument("--release-path", type=Path, default=ROOT / "config/release.json.gz")
    index(**vars(ap.parse_args()))
