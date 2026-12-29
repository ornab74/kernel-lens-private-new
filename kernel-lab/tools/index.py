# SPDX-License-Identifier: GPL-2.0-only
"""Index the debug-enabled builds produced here, preserving source evidence."""

import argparse
from collections import defaultdict
import gzip
import hashlib
import json
import re
import subprocess
import tempfile
from pathlib import Path
from fields import ROOT

SOURCES = {
    "targeted": "targeted",
    "adaptive": "adaptive",
    "original": "original",
    "ascending": "ascending",
    "monotone": "monotone",
    "guarded": "guarded",
    "control_o2": "original",
    "confirm_o2": "monotone",
    "adaptive_o2": "adaptive",
}
ARCHIVE_SHA256 = "392e4f76ff9c70efabf4dc6d35ed340934b8b8c58e1c02fe8e19c53d842d37d5"


def digest(file):
    return hashlib.sha256(Path(file).read_bytes()).hexdigest()


def command(*args, inputs=None):
    return subprocess.run(
        args, check=True, text=True, capture_output=True, input=inputs, errors="replace"
    ).stdout


def elf_id(file):
    return re.search(r"Build ID: ([0-9a-f]+)", command("readelf", "-n", file)).group(1)


def symbols(file):
    entries = []
    for row in command("nm", "-Sn", "--defined-only", file).splitlines():
        cols = row.split()
        if len(cols) == 4 and cols[2] in ("T", "t"):
            entries.append((int(cols[0], 16), int(cols[1], 16), cols[3]))
    return entries


def section(file, tmp):
    dest = tmp / "section"
    command("objcopy", "-O", "binary", "--only-section=.text", file, dest)
    return dest.read_bytes()


def source_address(text):
    match = re.match(r"(.+):(\d+)", text)
    if not match:
        return None
    return Path(match[1]).resolve(), int(match[2])


def validate_image(img, elf, obj, src, tmp):
    extracted = tmp / "payload"
    with extracted.open("wb") as f:
        subprocess.run(["bash", src / "scripts/extract-vmlinux", img], check=True, stdout=f)
    build_id = elf_id(elf)
    text = section(elf, tmp)
    if build_id != elf_id(extracted) or section(extracted, tmp) != text:
        raise ValueError("kernel payload and debug file differ")
    found = next(
        (
            int(r.split()[3], 16)
            for r in command("objdump", "-h", elf).splitlines()
            if len(r.split()) >= 4 and r.split()[1] == ".text"
        )
    )
    code = section(obj, tmp)
    object_syms = symbols(obj)
    start = next(a for a, s, k in symbols(elf) if k == "sort_r")
    pos = next(a for a, s, k in object_syms if k == "sort_r")
    # Require explicit call relocations and verify every other byte including padding.
    rel = command("objdump", "-r", "-j", ".text", obj)
    entries = re.findall(r"^([a-f0-9]+)\s+(\S+)\s+(\S+)", rel, re.M)
    targets = ["sort_r"] + (["sort_r_nearly_sorted"] if elf.name == "targeted" else [])
    if len(entries) != len(targets):
        raise ValueError("unexpected sort.o relocation layout")
    linked = text[start - found - pos : start - found - pos + len(code)]
    normalized = bytearray(linked)
    for (where, kind, unit), target in zip(entries, targets):
        if kind != "R_X86_64_PLT32" or not unit.startswith(target + "-"):
            raise ValueError("unexpected wrapper target")
        loc = int(where, 16)
        dest = next(a for a, s, k in object_syms if k == target)
        if loc + 4 + int.from_bytes(linked[loc : loc + 4], "little", signed=True) != dest:
            raise ValueError("linked wrapper does not call expected sort")
        normalized[loc : loc + 4] = code[loc : loc + 4]
    if code != normalized:
        raise ValueError("sort.o differs outside call relocation")
    if elf.name == "targeted":
        original = section(ROOT / "bin/original/sort.o", tmp)
        if not code.startswith(original):
            raise ValueError("ordinary sort code changed")
    hashes = {"bzImage": digest(img), "sort.o": digest(obj), "vmlinux": digest(elf)}
    if elf.name in ("adaptive", "targeted"):
        hashes["vmlinux.gz"] = hashlib.sha256(
            subprocess.check_output(["gzip", "-n", "-5", "-c", elf])
        ).hexdigest()
    return dict(
        buildID=build_id,
        textSHA256=hashlib.sha256(text).hexdigest(),
        codeBytes=len(code),
        binary=hashes,
    )


def index(src, images, out):
    src, images = src.resolve(), images.resolve()
    if not (src / "lib/sort_lab.c").exists() or digest(src / "lib/sort_lab.c") != digest(
        ROOT / "src/sort_lab.c"
    ):
        raise ValueError("use the patched test source tree from this build")
    records, files, lookups, fragments = [], [], {}, {}
    cache = {}
    builds = {}

    def filedata(path, rel):
        if path not in cache:
            lines = path.read_text(errors="replace").splitlines()
            cache[path] = (len(files), lines)
            files.append([str(rel), digest(path)])
        return cache[path]

    for build, variant in SOURCES.items():
        img = ROOT / "bin" / build / "bzImage"
        obj = img.parent / "sort.o"
        elf = images / build
        with tempfile.TemporaryDirectory() as tmp:
            meta = validate_image(img, elf, obj, src, Path(tmp))
        calls = symbols(elf)
        found = command(
            "addr2line", "-f", "-e", elf, inputs="".join(f"{a:x}\n" for a, _, _ in calls)
        ).splitlines()
        if len(found) != 2 * len(calls):
            raise ValueError("unexpected lookup count")
        rows = []

        def add(name, fileno, line, lookup, source, kind, size):
            if line < 1 or line > len(source):
                return False
            first = max(1, line - 3)
            excerpt = "\n".join(source[first - 1 : line + 8])
            row = (
                name,
                fileno,
                line,
                lookup if name != lookup else "",
                first,
                excerpt,
                kind,
                size,
            )
            if row not in lookups:
                lookups[row] = len(records)
                records.append(row)
            rows.append(lookups[row])
            return True

        sortpath = ROOT / "src" / (variant + ".c")
        sortno, sortlines = filedata(sortpath, "lib/sort.c")
        for i, (addr, size, name) in enumerate(calls):
            dwarf = found[i * 2]
            source = source_address(found[i * 2 + 1])
            if not source:
                continue
            path, lineno = source
            if not path.is_relative_to(src):
                continue
            rel = path.relative_to(src)
            if str(rel) == "lib/sort.c":
                path = sortpath
            if str(rel) == "include/linux/sort.h":
                path = (
                    ROOT
                    / "src"
                    / ("targeted-sort.h" if variant == "targeted" else "original-sort.h")
                )
            if not path.is_file():
                continue
            fid, lines = filedata(path, rel)
            add(name, fid, lineno, dwarf, lines, "entry", size)
        mapped = len(rows)
        inline_parent = "sort_r_nearly_sorted" if variant == "targeted" else "sort_r"
        addr, sz, _ = next(s for s in calls if s[2] == inline_parent)
        inlines = defaultdict(set)
        trace = command(
            "addr2line",
            "-f",
            "-i",
            "-e",
            elf,
            inputs="".join(f"{a:x}\n" for a in range(addr, addr + sz)),
        ).splitlines()
        for name, value in zip(trace[::2], trace[1::2]):
            loc = source_address(value)
            if loc and loc[0] == src / "lib/sort.c" and name not in (inline_parent, "??"):
                inlines[name].add(loc[1])
        for name, lines in sorted(inlines.items()):
            if not any(records[j][0] == name and records[j][1] == sortno for j in rows):
                add(name, sortno, min(lines), name, sortlines, "inline", None)
        meta.update(
            variant=variant,
            profile="-O2" if build.endswith("_o2") else "-Os",
            scanned=len(calls),
            mapped=mapped,
            entries=rows,
            sortFile=sortno,
            inlineParent=inline_parent,
        )
        builds[build] = meta
        fragments[variant] = "\n".join(sortlines)
        print(
            build,
            "resolved",
            mapped,
            "of",
            len(calls),
            "text entries and",
            len(rows) - mapped,
            "inlines",
            flush=True,
        )
    full_text = [""] * len(files)
    for path, (fid, _) in cache.items():
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != files[fid][1]:
            raise ValueError("source changed while indexing")
        full_text[fid] = raw.decode("utf-8")
    data = dict(
        linux="6.12.123",
        config=digest(ROOT / "config/x86_64.config"),
        archive=ARCHIVE_SHA256,
        builds=builds,
        files=files,
        fullText=full_text,
        records=records,
        sources=fragments,
        tests=(ROOT / "src/sort_lab.c").read_text(),
        hintTests=(ROOT / "src/sort_lab_hint.c").read_text(),
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(
        gzip.compress(
            json.dumps(data, separators=(",", ":")).encode(), compresslevel=6, mtime=0
        )
    )
    manifest = {
        name: {k: v for k, v in m.items() if k != "entries"} for name, m in builds.items()
    }
    out.with_name("builds.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(
        "Saved",
        len(records),
        "distinct records across",
        len(files),
        "source files and variants",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("src", type=Path)
    p.add_argument("images", type=Path)
    p.add_argument("--out", type=Path, default=ROOT / "catalog/index.json.gz")
    a = p.parse_args()
    index(a.src, a.images, a.out)
