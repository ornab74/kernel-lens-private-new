# SPDX-License-Identifier: GPL-2.0-only
"""Dispatch measured jobs by their build family. Keep the original guest runner unchanged."""
from run import boot as original


def boot(image,runtime,out,mode,selection="all",timeout=5400,cpus=1,suite="standard"):
    if image.name=="Image" and image.parent.name in ("rvbase","rvstack"):
        from rv_boot import boot as riscv
        if suite!="standard":
            raise ValueError("RISC-V recording uses the standard panel")
        return riscv(image,runtime,out,mode,selection,timeout,cpus)
    return original(image,runtime,out,mode,selection,timeout,cpus,suite)
