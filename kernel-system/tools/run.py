#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Boot one clean guest, check all contracts, save evidence. No host-mounted filesystems."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def cases():
    with (ROOT / "guest/cases.tsv").open() as f:
        return list(csv.DictReader(f, delimiter="\t"))


def check_interval(name,rec):
    """Sanity checks for these fixed jobs with the original QEMU counter.

    Each pass contains a tiny BusyBox control. No application in this
    registered suite performs less work than an inter-job supervisor gap.
    With icount shift=1, allow rounding, exception accounting and idle time.
    """
    user=rec["user"]
    if name=="noop" and not 100000<=user<=500000:
        raise ValueError("marker interval does not contain the expected control")
    if name!="noop" and user<1000000:
        raise ValueError("implausibly small application interval "+name)
    if 2*(user+rec["kernel"])>1.01*rec["virtual_ns"]+1000000:
        raise ValueError("instruction volume incompatible with virtual interval "+name)


def validate(text, selected, mode, out):
    for bad in ("LENS ERROR", "Kernel panic", "BUG:", "WARNING:", "Oops:", "not ok ",
                "FAILED", "Call Trace:", "general protection fault", "soft lockup"):
        if bad in text:
            raise ValueError("guest reported " + bad)
    if mode == "kunit":
        tests = re.findall(r"\bok [0-9]+ [^\n]+", text)
        suites = re.findall(r"# Subtest: ([^\n]+)", text)
        if "lib_sort" not in suites or len(suites) < 10 or not tests:
            raise ValueError("incomplete KUnit run")
        return dict(suites=suites, passed=[s for s in tests if "# SKIP" not in s],
                    skipped=[s for s in tests if "# SKIP" in s])
    if "LENS COMPLETE" not in text or "LENS READY " + mode not in text:
        raise ValueError("guest did not finish")
    checks = re.findall(r"^CHECK (\w+) (.+)$", text, re.M)
    required = ["prepare", "invariants"] + [x for x in selected if x != "noop"]
    if [k for k, v in checks] != required:
        raise ValueError("missing or duplicate check")
    counts = None
    if mode == "measure":
        with (out / "counters.csv").open() as f:
            counts = list(csv.reader(f))
        if len(counts) != len(selected):
            raise ValueError("unexpected number of marker intervals")
    records = {}
    keys = ("status", "virtual_ns", "minor_faults", "major_faults", "inblock",
            "oublock", "maxrss_kb")
    for row in re.findall(r"^RESULT (.+)$", text, re.M):
        name, *stats = row.split()
        if len(stats) != len(keys) or name in records or int(stats[0]):
            raise ValueError("bad guest result " + row)
        rec = dict(zip(keys, map(int, stats)))
        if counts is not None:
            serial, kernel, user = map(int, counts[len(records)])
            if serial != len(records) + 1 or min(kernel, user) < 100:
                raise ValueError("invalid instruction counts")
            rec.update(kernel=kernel, user=user)
            check_interval(name,rec)
        records[name] = rec
    if list(records) != selected:
        raise ValueError("wrong workload order or missing results")
    result = dict(checks=dict(checks), cases=records)
    if mode == "audit":
        audit = [json.loads(v) for v in re.findall(r"^AUDIT (.+)$", text, re.M)]
        if (len(audit) != 2 or not audit[0]["rollup_ok"] or audit[1]["swap_in"] < 1
                or audit[1]["swap_out"] < 1 or audit[1]["bytes"] != audit[1]["verified_pages"] * 4096):
            raise ValueError("missing additional checks")
        result["audit"] = audit
    return result


def compress_profile(raw, out, selected):
    want = {"functions"} | {n + ".trace" for n in selected}
    with tarfile.open(raw, "r:") as r, tarfile.open(out / "profiles.tar.gz", "w:gz") as w:
        for m in r:
            if not m.isfile() or m.size > 32 * 1024**2:
                continue
            name = m.name.removeprefix("./")
            want.remove(name)
            if m.size < 150:
                raise ValueError("empty trace " + name)
            info = tarfile.TarInfo(name)
            info.size = m.size
            w.addfile(info, r.extractfile(m))
    if want:
        raise ValueError("missing traces " + str(want))


def boot(image, runtime, out, mode, selection="all", timeout=5400, cpus=1, suite="standard"):
    if cpus != 1 and mode in ("measure", "profile"):
        raise ValueError("counted and profiled runs require one vCPU")
    all_ids = [c["id"] for c in cases()]
    if suite=="exporter":
        all_ids = ["noop","netprobe","hostprobe","fullprobe"]
    elif suite=="applications":
        from appuser import JOBS
        all_ids = ["noop",*JOBS]
    elif suite=="postgres":
        from pguser import JOBS
        all_ids=["noop",*JOBS]
    elif suite in ("hardware","bringup"):
        from deviceuser import JOBS
        all_ids = ["noop",*JOBS] if suite=="hardware" else ["noop"]
    elif suite!="standard":
        raise ValueError("unknown workload panel")
    # The bringup panel shares the device initramfs and requests just its control.
    if suite=="bringup" and selection=="all":
        selection="noop"
    selected = all_ids if selection == "all" else [c for c in all_ids if c in selection.split(",")]
    if not selected or (selection != "all" and set(selection.split(",")) != set(selected)):
        raise ValueError("unknown case")
    fw = Path(os.environ.get("QEMU_DATA", "/usr/share/qemu"))
    arm = image.name == "Image"
    qemu = shutil.which("qemu-system-aarch64" if arm else "qemu-system-x86_64")
    if not qemu:
        raise FileNotFoundError("Missing QEMU system emulator")
    runtime = runtime.resolve()
    image = image.resolve()
    out = out.resolve()
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(out)
    out.mkdir(parents=True, exist_ok=True)
    fd = None
    cmd = [qemu, "-nodefaults", "-no-user-config", "-display", "none", "-monitor", "none",
           "-serial", "stdio", "-nic", "none", "-no-reboot", "-machine", "pc,accel=tcg",
           "-cpu", "max", "-smp", str(cpus), "-m", "1536M", "-L", str(fw),
           "-bios", str(fw / "qboot.rom"), "-kernel", str(image), "-rtc",
           "base=2026-12-24T00:00:00,clock=vm"]
    base = "console=ttyS0,115200 panic=1"
    if arm:
        cmd[cmd.index("pc,accel=tcg")] = "virt,accel=tcg,gic-version=3"
        cmd[cmd.index("max")] = "cortex-a72"
        pos = cmd.index("-bios")
        del cmd[pos:pos+2]
        base = "console=ttyAMA0,115200 panic=1"
    meta = dict(schema=1, mode=mode, cpus=cpus, image=sha(image),
                qemu=subprocess.check_output([qemu, "-version"], text=True).splitlines()[0],
                qemu_sha256=sha(qemu), firmware="virt-direct" if arm else sha(fw / "qboot.rom"))
    if arm:
        meta.update(arch="arm64",cpu="cortex-a72")
    if suite!="standard":
        meta["suite"]=suite
    if mode == "kunit":
        cmd += ["-append", base + " kunit.enable=1 kunit_shutdown=reboot loglevel=7"]
    else:
        manifest = json.loads((runtime / "runtime.json").read_text())
        for name in ("guest.cpio", "ext4.raw", "counter.so"):
            if sha(runtime / name) != manifest[name]:
                raise ValueError("unexpected runtime file " + name)
        meta["runtime"] = manifest
        cmd += ["-initrd", str(runtime / "guest.cpio"), "-drive",
                "if=virtio,format=raw,snapshot=on,file=" + str(runtime / "ext4.raw"),
                "-append", base + " loglevel=5 kunit.enable=0 lens_mode=" + mode +
                " lens_cases=" + selection]
        if cpus == 1:
            cmd += ["-icount", "shift=1,align=off,sleep=off"]
        if mode == "measure":
            cmd += ["-plugin", str(runtime / "counter.so") + ",log=" + str(out / "counters.csv")]
        if mode == "audit":
            if cpus != 2:
                raise ValueError("audit requires two vCPUs")
            cmd[cmd.index("1536M")] = "512M"
            fd = tempfile.NamedTemporaryFile(dir=out, suffix=".raw")
            fd.truncate(320 * 1024**2)
            fd.flush()
            cmd += ["-drive", "if=virtio,format=raw,file=" + fd.name]
        if mode in ("profile", "coverage"):
            fd = tempfile.NamedTemporaryFile(dir=out, suffix=".raw")
            fd.truncate((256 if mode == "coverage" else 96) * 1024**2)
            fd.flush()
            cmd += ["-drive", "if=virtio,format=raw,file=" + fd.name]
    if suite in ("hardware","bringup"):
        from deviceuser import devices
        if arm or mode not in ("coverage","verify","profile","measure"):
            raise ValueError("unsupported guest role")
        devices(cmd,runtime,manifest,suite=="bringup")
    log = out / "serial.txt"
    before = time.monotonic()
    try:
        with log.open("wb") as f:
            subprocess.run(cmd, check=True, timeout=timeout, stdout=f, stderr=subprocess.STDOUT,
                           env=dict(os.environ, TMPDIR=str(out)))
        meta["host_elapsed_s"] = round(time.monotonic() - before, 2)
        meta.update(validate(log.read_text(errors="replace"), selected, mode, out))
        if mode == "coverage":
            expected = int(re.search(r"GCOV FILES (\d+)", log.read_text())[1])
            with tarfile.open(fd.name, "r:") as tar, tarfile.open(
                    out / "coverage.tar.gz", "w:gz") as dst:
                copied = set()
                for m in tar:
                    if not m.isfile():
                        continue
                    name = m.name.removeprefix("./")
                    if (name in copied or not re.fullmatch(r"[\w.+/-]+\.gcda", name)
                            or Path(name).is_absolute() or ".." in Path(name).parts
                            or m.size > 16 * 1024 ** 2):
                        raise ValueError(name)
                    copied.add(name)
                    inf = tarfile.TarInfo(name)
                    inf.size = m.size
                    dst.addfile(inf, tar.extractfile(m))
                if len(copied) != expected:
                    raise ValueError("partial coverage export")
            meta["gcda"] = expected
        elif mode == "profile":
            compress_profile(Path(fd.name), out, selected)
        meta["artifacts"] = {f.name: sha(f) for f in out.iterdir() if f.suffix != ".raw"}
        (out / "trial.json").write_text(json.dumps(meta, indent=2) + "\n")
        print(image.parent.name, mode, out.name, "checked",
              len(meta.get("cases", meta.get("suites", []))), meta["host_elapsed_s"], "s", flush=True)
        return meta
    except Exception:
        print(log.read_text(errors="replace")[-1600:] if log.exists() else "boot failed", flush=True)
        raise
    finally:
        if fd:
            fd.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("image", type=Path)
    parser.add_argument("runtime", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("mode", choices=("kunit", "measure", "profile", "verify", "coverage", "audit"))
    parser.add_argument("--suite",choices=["standard","exporter","applications","hardware","bringup","postgres"],default="standard")
    parser.add_argument("--cases", default="all")
    parser.add_argument("--timeout", type=int, default=1200)
    parser.add_argument("--cpus", type=int, default=1)
    options = vars(parser.parse_args())
    options["selection"] = options.pop("cases")
    boot(**options)
