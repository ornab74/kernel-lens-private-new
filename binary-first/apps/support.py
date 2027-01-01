"""Offline audit and timing support. This module has no role in prompt inference."""
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess

from language import ROOT, require


def binary(path, raw):
    path.write_bytes(raw)
    path.chmod(0o700)


def h(raw):
    return sha256(raw).hexdigest()


def hashes(*names):
    return {str(s): h((ROOT/s).read_bytes()) for s in names}


def store(path, data, create):
    raw = (json.dumps(data, sort_keys=True, indent=2, allow_nan=False)+"\n").encode()
    if create and not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as out:
            out.write(raw)
    require(path.read_bytes() == raw, "record differs "+str(path.name))


def cc_command(cc, out):
    path = shutil.which(cc)
    require(path is not None, "missing "+cc)
    if cc == "gcc":
        return [path, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                "-fPIE", "-pie", "-Wl,-z,now,-z,relro,-z,noexecstack", "-o", out, "-x", "c", "-"]
    require(cc == "tcc", "unknown baseline")
    prefix = ["-B"+os.environ["TCC_HOME"]] if "TCC_HOME" in os.environ else []
    return [path, *prefix, "-I/usr/include/x86_64-linux-gnu", "-o", out, "-x", "c", "-"]


def build(cc, output, source):
    cmd = cc_command(cc, output)
    proc = subprocess.run(cmd, input=source, capture_output=True, timeout=30)
    require(proc.returncode == 0 and not proc.stderr, (cc, "compile", proc.stderr[:900]))


def check_process(command, data, correct, label, timeout=12):
    run = subprocess.run(command, input=data, capture_output=True, timeout=timeout,
                         env={"LC_ALL": "C", "PATH": os.defpath})
    if (run.returncode, run.stdout) != correct or run.stderr:
        raise ValueError((label, "expected", correct[0], len(correct[1]), h(correct[1]),
                          "actual", run.returncode, len(run.stdout), h(run.stdout), run.stderr[:360]))


def status(path):
    return {k: int(v.strip()) for k, v in (row.split(":", 1)
            for row in Path(path).read_text().splitlines())
            if k in {"NoNewPrivs", "Seccomp", "Seccomp_filters"}}


def hardened(app):
    """Observe our own child while it waits for input after policy installation."""
    import time
    parent = status("/proc/self/status")
    with subprocess.Popen([app], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, env={}) as child:
        try:
            stop = time.monotonic()+3
            while time.monotonic() < stop and child.poll() is None:
                s = status(f"/proc/{child.pid}/status")
                if (s.get("NoNewPrivs") == 1 and s.get("Seccomp") == 2
                        and s.get("Seccomp_filters", 0) == parent.get("Seccomp_filters", 0)+1):
                    return True
                time.sleep(.001)
            return False
        finally:
            child.communicate(input=b"", timeout=5)
