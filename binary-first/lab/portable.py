"""Directly materialize the observed 256-byte behavior on three Linux architectures."""

import argparse
from pathlib import Path
import struct

from pixels import require
from proof import bounded_file, write_new
import raster


# Literal 32-bit instruction words for a read, transform and write loop.
# Only the data page depends on the requested function. The input never
# controls an instruction, target address or syscall number.
AARCH64 = (
    0xd14007ff, 0xd2a00825,  # 4 KiB on stack, curve address in X5
    0x910003e1, 0xd2800000, 0xd2820002, 0xd28007e8, 0xd4000001,
    0xf100001f, 0x540002eb, 0x54000280,
    0xaa0003e2, 0xaa0103e3, 0x8b020024,
    0x39400066, 0x8b0600a7, 0x394000e6, 0x39000066, 0x91000463, 0xeb04007f, 0x54ffff41,
    0xd2800020, 0xd2800808, 0xd4000001, 0xf100001f, 0x540000ed,
    0x8b000021, 0xeb000042, 0x54ffff21, 0x17ffffe6,
    0xd2800000, 0x14000002, 0xd2800020, 0xd2800ba8, 0xd4000001,
)
RISCV64 = (
    0x004102b7, 0x00001337, 0x40610133,  # T0 points to the curve, T1 holds 4096
    0x00000513, 0x00010593, 0x00030613, 0x03f00893, 0x00000073,
    0x04054a63, 0x04050463, 0x00050613, 0x00058393, 0x00c58e33,
    0x0003ce83, 0x01d28f33, 0x000f4e83, 0x01d38023, 0x00138393, 0xffc396e3,
    0x00100513, 0x04000893, 0x00000073, 0x00a05e63, 0x00a585b3,
    0x40a60633, 0xfe0614e3, 0xfa0002e3,
    0x00000513, 0x00000463, 0x00100513, 0x05d00893, 0x00000073,
)
TARGETS = {"aarch64": (183, AARCH64), "riscv64": (243, RISCV64)}
ALIGN = 65536


def emit(arch, response):
    require(type(response) is bytes and len(response) == 256, "expected one 256-byte response")
    if arch == "x86_64":
        return raster.lookup(response)
    require(arch in TARGETS, "unsupported platform")
    machine, words = TARGETS[arch]
    header = bytearray(raster.header(raster.ENTRY+len(words)*4, len(response)))
    struct.pack_into("<H", header, 18, machine)
    # A 64 KiB file and virtual-address boundary also supports 4 KiB kernels.
    struct.pack_into("<Q", header, 64+48, ALIGN)
    struct.pack_into("<QQQ", header, 64+56+8, ALIGN, raster.BASE+ALIGN, raster.BASE+ALIGN)
    struct.pack_into("<Q", header, 64+56+48, ALIGN)
    code = struct.pack("<"+"I"*len(words), *words)
    return (bytes(header)+code).ljust(ALIGN, b"\0")+response


def behavior(image):
    if len(image) <= raster.DATA+256:
        return raster.lift(image)[2]
    require(len(image) == ALIGN+256 and any(
        emit(arch, image[-256:]) == image for arch in TARGETS), "unsupported filter")
    return image[-256:]


if __name__ == "__main__":
    abi = argparse.ArgumentParser(description=__doc__)
    abi.add_argument("image", type=Path)
    abi.add_argument("arch", choices=["x86_64", *TARGETS])
    abi.add_argument("output", type=Path)
    args = abi.parse_args()
    function = behavior(bounded_file(args.image, ALIGN+256))
    write_new(args.output, emit(args.arch, function), executable=True)
