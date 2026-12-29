#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Keep the upstream RISC-V defaults. Add the same profiling and unit suites as on Arm64.
set -euo pipefail
src=$1
obj=$2
mkdir -p "$obj"
cross=(make -C "$src" O="$obj" ARCH=riscv CROSS_COMPILE=riscv64-linux-gnu-)
"${cross[@]}" defconfig
cp "$obj/.config" "$obj/initial.config"
"$src/scripts/config" --file "$obj/.config" -d DEBUG_INFO_NONE -e DEBUG_INFO_DWARF4 \
    -e DEBUG_INFO_REDUCED -d DEBUG_INFO_COMPRESSED_NONE -e DEBUG_INFO_COMPRESSED_ZSTD \
    -e FTRACE -e FUNCTION_TRACER -e DYNAMIC_FTRACE -e FUNCTION_PROFILER \
    -d FUNCTION_GRAPH_TRACER -e FTRACE_SYSCALLS -e TRACEPOINTS -e DEBUG_FS \
    -e KUNIT -e RUNTIME_TESTING_MENU -e TEST_SORT -e STRING_KUNIT_TEST \
    -e STRING_HELPERS_KUNIT_TEST -e CPUMASK_KUNIT_TEST -e LIST_KUNIT_TEST \
    -e HASHTABLE_KUNIT_TEST -e CMDLINE_KUNIT_TEST -e RATIONAL_KUNIT_TEST \
    -e MEMCPY_KUNIT_TEST -e RESOURCE_KUNIT_TEST -e SYSCTL_KUNIT_TEST
"${cross[@]}" olddefconfig
for key in 64BIT SMP SERIAL_8250_CONSOLE BLK_DEV_INITRD DEVTMPFS PROC_FS SYSFS TMPFS \
    FUNCTION_PROFILER DYNAMIC_FTRACE DEBUG_INFO_DWARF4 DEBUG_INFO_COMPRESSED_ZSTD \
    EXT4_FS VIRTIO_BLK KUNIT MODULES SWAP;do
    grep -qx "CONFIG_$key=y" "$obj/.config" || { echo "missing $key"; exit 1; }
done
