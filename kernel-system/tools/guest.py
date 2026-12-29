#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Build an allowlisted Debian 13 initramfs for the selected guest architecture."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import csv

ROOT = Path(__file__).resolve().parents[1]
etc = ROOT / "guest"
parser = argparse.ArgumentParser()
parser.add_argument("source", type=Path, help="pristine Linux source directory")
parser.add_argument("runtime", type=Path, help="write boot inputs here")
parser.add_argument("--prefix", type=Path, default=Path("/"), help="extra Debian packages")
parser.add_argument("--busybox", type=Path, default=Path("/usr/bin/busybox"))
parser.add_argument("--exporter", type=Path, help="add a separate Node Exporter guest panel")
parser.add_argument("--hardware",type=Path,help="private emulated storage and network panel")
parser.add_argument("--applications", type=Path, help="extra packages for the independent application panel")
parser.add_argument("--postgres",type=Path,help="add the independent PostgreSQL 17 panel")
parser.add_argument("--headers", type=Path, help="kernel objects supplying generated headers for Kbuild")
ports=parser.add_mutually_exclusive_group()
ports.add_argument("--arm64-root", type=Path, help="use unpacked arm64 Debian software")
ports.add_argument("--riscv64-root", type=Path, help="use unpacked riscv64 Debian software")
parser.add_argument("--sysroot", type=Path, help="optional cross-toolchain sysroot")
parser.add_argument("--coverage", action="store_true", help="add coverage-only dump step")
parser.add_argument("--audit", action="store_true", help="add two-CPU swap and contract checks")
args = parser.parse_args()
if int(args.hardware is not None)+int(args.audit)+int(args.exporter is not None)+int(args.applications is not None)+int(args.postgres is not None)>1:
    parser.error("choose only one application role")
port_root=args.arm64_root or args.riscv64_root
if args.coverage and (args.audit or port_root):
    parser.error("the x86-64 coverage image uses a separate one-CPU run")
if args.hardware and (not args.coverage or port_root):
    parser.error("add --coverage for the x86-64 device fixture")
src = args.source.resolve()
out = args.runtime.resolve()
prefix = args.prefix.resolve()
out.mkdir(parents=True, exist_ok=True)
library_dir = prefix / "usr/lib/x86_64-linux-gnu"
tools = dict(os.environ, LD_LIBRARY_PATH=str(library_dir), LC_ALL="C")
arm = port_root.resolve() if port_root else None
target="riscv64" if args.riscv64_root else "aarch64"
if arm:
    import armuser
    armuser.configure(target)
cc = [target+"-linux-gnu-gcc"] if arm else ["gcc"]
if arm and args.sysroot:
    cc += ["--sysroot=" + str(args.sysroot.resolve())]
cross = {k:v for k,v in os.environ.items() if not arm or k not in ("C_INCLUDE_PATH","LIBRARY_PATH")}


def compile_tools():
    subprocess.run(cc + ["-O2", "-Wall", "-Wextra", "-Werror", "-static", "-no-pie",
                    "-Wl,--section-start=.work_marker=0x26000000", etc / "run.c",
                    "-o", out / "run"], check=True,env=cross)
    names = subprocess.check_output([target+"-linux-gnu-nm" if arm else "nm", out / "run"])
    assert b"0000000026000000 T boundary\n" in names
    flags = [f'-DLENS_TARGET="{target}"'] if arm else []
    subprocess.run(["gcc", "-O2", *flags, "-Wall", "-Wextra", "-Werror", "-fPIC", "-shared",
                    "-fvisibility=hidden", "-I" + str(ROOT / "vendor"),
                    "-I" + str(prefix / "usr/include/glib-2.0"),
                    "-I" + str(library_dir / "glib-2.0/include"),
                    ROOT / "tools/counter.c", "-o", out / "counter.so"], check=True)


def disk():
    cmd = prefix / "usr/sbin/mke2fs"
    env = dict(tools, MKE2FS_CONFIG=str(prefix / "etc/mke2fs.conf"),
               E2FSPROGS_FAKE_TIME="1798070400")
    path = out / "ext4.raw"
    with path.open("wb") as f:
        f.truncate(256 * 1024 * 1024)
    subprocess.run([cmd, "-q", "-t", "ext4", "-F", "-U",
                    "11111111-1111-4111-8111-111111111111", "-E",
                    "lazy_itable_init=0,lazy_journal_init=0,hash_seed=11111111-1111-4111-8111-111111111111",
                    str(path)], env=env, check=True)


files = {}


def add(dest, data=b"", mode=0o100644):
    name = str(dest).strip("/")
    if not name or ".." in name.split("/"):
        raise ValueError(dest)
    if isinstance(data, str):
        data = data.encode()
    for parent in Path(name).parents:
        if str(parent) != ".":
            files.setdefault(str(parent), (0o40755, b""))
    if name in files and files[name] != (mode, data):
        raise ValueError("conflicting guest path " + name)
    files[name] = (mode, data)


def executable(dest, path=None):
    if arm:
        from armuser import executable as add_arm
        add_arm(arm, add, files, str(dest))
        return
    if path is None:
        rel = str(dest).lstrip("/")
        path = prefix / rel if (prefix / rel).exists() else Path("/") / rel
    add(dest, path.read_bytes(), 0o100755)
    deps = subprocess.check_output(["ldd", path], env=tools, text=True)
    if "not found" in deps:
        raise ValueError(deps)
    for lib in re.findall(r"(?:=> |^\s*)(/[^ \t\n]+) \(", deps, re.MULTILINE):
        target = lib
        if prefix != Path("/") and Path(lib).is_relative_to(prefix):
            target = "/" + str(Path(lib).relative_to(prefix))
        add(target, Path(lib).read_bytes(), 0o100755)


def software():
    for folder in ("bin", "dev", "sys", "proc", "data", "tmp", "empty", "usr/sbin"):
        add(folder, mode=0o40755)
    add("dev/console", mode=0o20600)
    add("dev/null", mode=0o20666)
    add("etc/passwd", "root:x:0:0:root:/tmp/home:/bin/sh\n")
    add("etc/group", "root:x:0:\n")
    add("etc/hosts", "127.0.0.1 localhost\n")
    add("etc/nsswitch.conf", "hosts: files\npasswd: files\ngroup: files\n")
    add("etc/os-release", "NAME=KernelLens\nID=debian\n")
    add("etc/mtab", "/proc/self/mounts", 0o120777)
    add("bin/busybox", (arm/"usr/bin/busybox" if arm else args.busybox).read_bytes(), 0o100755)
    add("bench/run", (out / "run").read_bytes(), 0o100755)
    for name in ("init", "job.sh", "work.py", "Build.mk"):
        add(name if name == "init" else "bench/" + name,
            (etc / name).read_bytes(), 0o100755)
    if args.audit:
        add("bench/audit.py", (etc / "audit.py").read_bytes(), 0o100755)
        subprocess.run(cc + ["-O2", "-Wall", "-Wextra", "-Werror", "-static", "-no-pie",
                        etc / "resident.c", "-o", out / "resident"], check=True,env=cross)
        add("bench/resident", (out / "resident").read_bytes(), 0o100755)
        mode, sequence = files["init"]
        sequence = sequence.replace(b"umount /data",
            b"/bin/busybox mkswap /dev/vdb\n/bin/busybox swapon /dev/vdb\n"
            b"python3.13 /bench/audit.py\n/bin/busybox swapoff /dev/vdb\numount /data")
        assert b"python3.13 /bench/audit.py" in sequence
        files["init"] = mode, sequence
    if args.coverage:
        add("bench/coverage.py", (etc / "coverage.py").read_bytes(), 0o100755)
        mode, sequence = files["init"]
        sequence = sequence.replace(b'echo "LENS READY $mode $names"',
            b'mount -t debugfs debugfs /sys/kernel/debug\n'
            b'echo 1 > /sys/kernel/debug/gcov/reset\n'
            b'echo "LENS READY $mode $names"')
        sequence = sequence.replace(b'if test "$mode" = profile; then\n    /bin/busybox tar',
            b'if test "$mode" = coverage; then\n    python3.13 /bench/coverage.py\n    /bin/busybox tar')
        assert b"gcov/reset" in sequence and b"python3.13 /bench/coverage.py" in sequence
        files["init"] = mode, sequence
    with (etc / "cases.tsv").open() as f:
        cases = list(csv.DictReader(f, delimiter="\t"))
    if args.exporter:
        if arm:
            raise ValueError("this extension requires x86-64")
        executable("/usr/bin/prometheus-node-exporter", args.exporter.resolve())
        add("bench/export.py",(etc/"export.py").read_bytes(),0o100755)
        mode, sequence = files["init"]
        sequence = sequence.replace(b'echo "LENS READY $mode $names"',
            b'export GOMAXPROCS=1\n'
            b'prometheus-node-exporter --web.listen-address=127.0.0.1:9100 '
            b'--web.disable-exporter-metrics --log.level=error >/tmp/node.log 2>&1 &\n'
            b'nodepid=$!\n'
            b'python3.13 /bench/export.py ready || { cat /tmp/node.log; exit 1; }\n'
            b'echo "LENS READY $mode $names"')
        sequence=sequence.replace(b'/bin/sh /bench/job.sh', b'python3.13 /bench/export.py')
        sequence=sequence.replace(b'umount /data',b'kill "$nodepid"\nwait "$nodepid" || true\numount /data')
        assert b'nodepid=' in sequence and b'job.sh' not in sequence
        files["init"] = mode, sequence
        add("bench/ids","noop\nnetprobe\nhostprobe\nfullprobe\n")
    else:
        add("bench/ids", "\n".join(c["id"] for c in cases) + "\n")
    for name in ("python3.13 git grep find du cp diff cmp wc dd stat tar gzip ps free "
                 "vmstat make gcc as ld redis-server redis-cli redis-benchmark "
                 "iostat pidstat netstat").split():
        executable("/usr/bin/" + name)
    if arm:
        from armuser import software as arm_software
        arm_software(arm, add, files)
        return
    home = Path("/usr/lib/python3.13")
    for p in sorted(home.rglob("*.py")):
        if any(x in p.parts for x in ("test", "tests", "idlelib", "turtledemo", "venv")):
            continue
        add(p, p.read_bytes())
    for p in sorted((home / "lib-dynload").glob("*.so")):
        if p.name.split(".")[0] in ("_tkinter", "_dbm", "_gdbm", "_curses", "_curses_panel",
                                    "_uuid", "_ctypes", "_ctypes_test", "_decimal", "readline"):
            continue
        executable(p)
    gcc = Path("/usr/lib/gcc/x86_64-linux-gnu/14")
    for name in ("cc1", "collect2"):
        executable("/usr/libexec/gcc/x86_64-linux-gnu/14/" + name)
    for name in ("crtbeginS.o", "crtendS.o", "libgcc.a", "libgcc_s.so", "liblto_plugin.so"):
        add(gcc / name, (gcc / name).read_bytes())
    for name in ("Scrt1.o", "crti.o", "crtn.o", "libc_nonshared.a", "libc.so", "libgcc_s.so.1"):
        lib = Path("/usr/lib/x86_64-linux-gnu") / name
        add(lib, lib.read_bytes(), 0o100755 if name == "libgcc_s.so.1" else 0o100644)
    for p in Path("/usr/include").glob("*.h"):
        add(p, p.read_bytes())
    for root in [Path("/usr/include") / sub for sub in
                 ("x86_64-linux-gnu", "linux", "asm-generic", "net", "netinet", "arpa", "rpc")] + [gcc / "include"]:
        for p in root.rglob("*.h"):
            add(p, p.read_bytes())


def fixture():
    # Workload bytes always come from the same, unmodified release.
    items = {"lib/string.c"}
    for part in ("lib", "mm", "kernel", "fs", "net/core", "drivers/base",
                 "tools/lib", "include/linux", "fs/proc", "init", "block", "scripts"):
        candidates = sorted(p.relative_to(src).as_posix() for p in (src / part).glob("*.[ch]")
                            if 50 <= p.stat().st_size <= 24000 and not p.is_symlink())
        items.update(candidates[:36])
    lines = 0
    payload = bytearray()
    for name in sorted(items):
        data = (src / name).read_bytes()
        add("fixture/project/" + name, data)
        lines += sum(b"return " in l for l in data.split(b"\n"))
        payload.extend(data)
    payload = (payload * 4)[:2097152]
    assert len(payload) == 2097152
    add("fixture/payload", bytes(payload))
    add("fixture/count", str(len(items)) + "\n")
    add("fixture/returns", str(lines) + "\n")
    for name in ("basic/fixdep.c", "unifdef.c", "include/xalloc.h"):
        add("fixture/host/" + Path(name).name, (src / "scripts" / name).read_bytes())
    add("fixture/in.c", "#ifdef LENS\nint ok;\n#else\nint alt;\n#endif\n")
    add("fixture/out.c", "int ok;\n")
    print(len(items), "Linux source files,", len(payload), "bytes of corpus stream")


def write():
    # Kernel newc format. Constant timestamps and sorted names.
    manifest = {}
    devices = {"dev/console": (5, 1), "dev/null": (1, 3)}
    path = out / "guest.cpio"
    with path.open("wb") as f:
        for ino, (name, (mode, data)) in enumerate(sorted(files.items()) +
                                                  [("TRAILER!!!", (0, b""))], 1):
            encoded = name.encode() + b"\0"
            fields = (ino, mode, 0, 0, 2 if mode == 0o40755 else 1, 1798070400,
                      len(data), 0, 0, *devices.get(name, (0, 0)), len(encoded), 0)
            f.write(b"070701" + "".join("%08x" % v for v in fields).encode() + encoded)
            f.write(b"\0" * (-f.tell() % 4))
            f.write(data)
            f.write(b"\0" * (-f.tell() % 4))
            if mode:
                manifest[name] = [oct(mode), len(data), hashlib.sha256(data).hexdigest()]
        f.write(b"\0" * (-f.tell() % 512))
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n")
    with (out / "runtime.json").open("w") as fw:
        result = {}
        items=["manifest.json", "guest.cpio", "ext4.raw", "counter.so", "run"]
        if args.hardware:
            items.append("usb.raw")
        for item in items:
            with (out / item).open("rb") as f:
                result[item] = hashlib.file_digest(f, "sha256").hexdigest()
        json.dump(result, fw, indent=2, sort_keys=True)
        fw.write("\n")
    print(path, path.stat().st_size, "bytes")


if __name__ == "__main__":
    compile_tools()
    disk()
    software()
    fixture()
    if args.postgres:
        if arm:
            parser.error("PostgreSQL needs an x86-64 image")
        from pguser import install
        install(args.postgres.resolve(),files,add)
    if args.hardware:
        from deviceuser import install
        install(out,args.hardware.resolve(),files,add)
    if args.applications:
        if arm or not args.headers:
            parser.error("applications needs --headers pointing at a compiled x86-64 tree")
        from appuser import install
        install(src,args.headers.resolve(),args.applications.resolve(),files,add,executable)
    if args.coverage and (args.exporter or args.applications or args.postgres):
        # Service setup is not part of the coverage window.
        mode,sequence=files["init"]
        marker=b'echo "LENS READY $mode $names"'
        reset=b'echo 1 > /sys/kernel/debug/gcov/reset\n'
        if sequence.count(reset)!=1 or sequence.count(marker)!=1:
            raise ValueError("cannot move coverage start")
        sequence=sequence.replace(reset,b"").replace(marker,reset+marker)
        files["init"]=mode,sequence
    write()
