# SPDX-License-Identifier: GPL-2.0-only
"""Native bridge. Only the two named, self-contained lab objects are linked."""

import contextlib
import struct
import subprocess
import tempfile
from pathlib import Path
from fields import ROOT


@contextlib.contextmanager
def measurement(targeted=False):
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        link = [t / "ref.o", t / "next.o"]
        if targeted:
            link = [
                "-Dref_sort_r=sort_r",
                "-Dnext_sort_r=sort_r_nearly_sorted",
                ROOT / "bin/targeted/sort.o",
            ]
        for name, prefix in () if targeted else (("original", "ref"), ("adaptive", "next")):
            origin = ROOT / "bin" / name / "sort.o"
            if subprocess.check_output(["nm", "-u", origin]):
                raise ValueError("external dependencies")
            obj = t / (prefix + ".o")
            subprocess.run(
                [
                    "objcopy",
                    "--redefine-sym",
                    "sort=" + prefix + "_sort",
                    "--redefine-sym",
                    "sort_r=" + prefix + "_sort_r",
                    origin,
                    obj,
                ],
                check=True,
            )
            for file, dest in [(origin, t / "old"), (obj, t / "new")]:
                subprocess.run(
                    ["objcopy", "-O", "binary", "--only-section=.text", file, dest], check=True
                )
            if (t / "old").read_bytes() != (t / "new").read_bytes():
                raise ValueError("text changed")
        subprocess.run(
            [
                "gcc",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-O2",
                "-fno-pie",
                "-no-pie",
                ROOT / "tools/measure.c",
                *link,
                "-o",
                t / "run",
            ],
            check=True,
        )
        with subprocess.Popen(
            [t / "run"], stdin=subprocess.PIPE, stdout=subprocess.PIPE
        ) as proc:

            def execute(mode, values):
                if mode not in (0, 1) or not 32 <= len(values) <= 4096:
                    raise ValueError("outside experiment")
                proc.stdin.write(
                    struct.pack("<II", mode, len(values))
                    + values.astype("<u4", copy=False).tobytes()
                )
                proc.stdin.flush()
                result = proc.stdout.read(8)
                if len(result) != 8:
                    raise ValueError(f"unverified result, native process code {proc.wait()}")
                return struct.unpack("<Q", result)[0]

            try:
                yield execute
            finally:
                proc.stdin.close()
                if proc.wait() != 0:
                    raise ValueError("native measurement failed")
