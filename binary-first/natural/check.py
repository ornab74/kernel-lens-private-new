"""Run verification inside fresh private directories. Never run a supplied, unchecked ELF."""
import os
from pathlib import Path
import platform
import shutil
import subprocess
from tempfile import TemporaryDirectory

from machine import evaluate
from program import parse
from reader import decode
from recover import recover
from shared import check, save, sha
from writer import image


def generated(answer):
    check(platform.machine() == "x86_64" and platform.system() == "Linux", "requires Linux x86-64")
    plan = parse(answer)
    raw = image(plan)
    check(decode(raw) == plan, "decoded native instructions differ from proposed actions")
    return plan, raw


def run(path, data, timeout=4):
    p = subprocess.run([path], input=data, capture_output=True, timeout=timeout, env={"LC_ALL": "C"})
    check(p.returncode in (0, 1, 2, 3, 4) and not p.stderr,
          f"unexpected child status {p.returncode}, stderr {p.stderr[:100]!r}")
    return p.returncode, p.stdout


def build(cc, source, path):
    target = shutil.which(cc)
    check(target, "missing verifier "+cc)
    if cc == "gcc":
        flags = ["-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-fPIE", "-pie",
                 "-Wl,-z,now,-z,relro,-z,noexecstack"]
    else:
        check(cc == "tcc", "unsupported C verifier")
        flags = ["-B"+os.environ["TCC_HOME"]] if "TCC_HOME" in os.environ else []
    r = subprocess.run([target, *flags, "-x", "c", "-", "-o", path], input=source, capture_output=True, timeout=30)
    check(not r.returncode and not r.stderr, f"bad reference build {r.stderr[:300]!r}")


def agreement(steps, native, expected, source):
    check(native == expected,
          f"{source} differs on test {steps}, status {native[0]}, SHA {sha(native[1])}, "
          f"expected {expected[0]}, SHA {sha(expected[1])}")


def verify(answer, cases, compilers=("gcc", "tcc")):
    """Require every supplied (input, (status, output)) pair. Check the native path first."""
    plan, raw = generated(answer)
    check(cases, "no test cases")
    with TemporaryDirectory() as workspace:
        folder = Path(workspace)
        save(folder/"program", raw, True)
        for j, (data, truth) in enumerate(cases):
            agreement(j, run(folder/"program", data), truth, "direct")
            agreement(j, evaluate(plan, data), truth, "independent evaluator")
        src = recover(raw)
        for tool in compilers:
            runfile = folder/tool
            build(tool, src, runfile)
            for j, (data, truth) in enumerate(cases):
                agreement(j, run(runfile, data), truth, tool)
    return raw, src
