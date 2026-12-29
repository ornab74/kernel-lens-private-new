# SPDX-License-Identifier: GPL-2.0-only
"""Virtual controllers and guest-only transfers. No host network or block devices."""
import os
from pathlib import Path
import re
import subprocess
from provenance import ROOT,digest

JOBS=("sata","usb","scsi","adapter")
TITLES=("AHCI SATA · ext4","USB 3 storage · FAT32","Virtio SCSI · ext4","E1000 to Virtio · HTTP")


def install(out,extras,files,add):
    ip=extras/"usr/bin/ip"
    add("usr/bin/ip",ip.read_bytes(),0o100755)
    lib=extras/"usr/lib/x86_64-linux-gnu"
    env=dict(os.environ,LD_LIBRARY_PATH=str(lib),LC_ALL="C")
    deps=subprocess.check_output(["ldd",ip],env=env,text=True)
    if "not found" in deps:
        raise ValueError(deps)
    for name in re.findall(r"(?:=> |^\s*)(/[^ \t\n]+) \(",deps,re.MULTILINE):
        f=Path(name)
        loc="lib/x86_64-linux-gnu/"+f.name if f.is_relative_to(lib) else str(f).lstrip("/")
        if loc not in files:
            add(loc,f.read_bytes(),0o100755)
    add("bench/device-fixture","virtual devices\n")
    add("bench/hardware.sh",(ROOT/"guest/hardware.sh").read_bytes(),0o100755)
    files["bench/ids"]=(0o100644,("\n".join(["noop",*JOBS])+"\n").encode())
    mode,seq=files["init"]
    seq=seq.replace(b'/bin/sh /bench/job.sh',b'/bin/sh /bench/hardware.sh')
    seq=seq.replace(b'echo 1 > /sys/kernel/debug/gcov/reset',
        b'if test "$mode" = coverage && ! grep -q lens_include_boot /proc/cmdline; then\n'
        b'    echo 1 > /sys/kernel/debug/gcov/reset\n'
        b'fi')
    # The combined fixture must export ordinary function traces as well as
    # line counters. The coverage-only guest originally exported just .gcda.
    before=b'if test "$mode" = coverage; then\n    python3.13 /bench/coverage.py\n    /bin/busybox tar'
    if seq.count(before)!=1:
        raise ValueError("missing coverage export")
    seq=seq.replace(before,b'if test "$mode" = coverage; then\n    python3.13 /bench/coverage.py\nfi\n'
                      b'if test "$mode" = coverage || test "$mode" = profile; then\n    /bin/busybox tar')
    if b'lens_include_boot' not in seq or b'/bench/hardware.sh' not in seq:
        raise ValueError("invalid device init")
    files["init"]=(mode,seq)
    image=out/"usb.raw"
    with image.open("xb") as f:
        f.truncate(96*1024*1024)
    subprocess.run([extras/"usr/sbin/mkfs.fat","--invariant","-F","32","-n","KERNELLAB",image],
                   env=env,check=True)


def devices(cmd, runtime, manifest, include_boot):
    if manifest.get("usb.raw")!=digest(runtime/"usb.raw"):
        raise ValueError("wrong USB fixture")
    if include_boot:
        cmd[cmd.index("-append")+1]+=" lens_include_boot"
    i=cmd.index("-nic")
    if cmd[i+1]!="none":
        raise ValueError("unexpected network backend")
    del cmd[i:i+2]
    for id,image in [("sata","ext4.raw"),("usbdisk","usb.raw"),("scsi","ext4.raw")]:
        cmd+=["-drive","if=none,format=raw,snapshot=on,id="+id+",file="+str(runtime/image)]
    cmd+=["-device","ich9-ahci,id=ahci",
          "-device","ide-hd,drive=sata,bus=ahci.0,serial=lab-sata",
          "-device","virtio-scsi-pci,id=sv",
          "-device","scsi-hd,drive=scsi,bus=sv.0,serial=lab-scsi",
          "-device","qemu-xhci,id=usb",
          "-device","usb-storage,drive=usbdisk,bus=usb.0,serial=lab-usb",
          "-device","usb-tablet,bus=usb.0",
          "-netdev","hubport,id=left,hubid=0",
          "-netdev","hubport,id=right,hubid=0",
          "-device","e1000,netdev=left,mac=52:54:00:30:01:01,romfile=",
          "-device","virtio-net-pci,netdev=right,mac=52:54:00:30:01:02,romfile="]
