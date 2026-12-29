#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
src=$(realpath "$1")
obj=$(realpath -m "$2")
arch=${3:-x86_64}
case "$arch" in
    x86_64) preset=x86_64_defconfig ;;
    arm64) preset=defconfig
           export CROSS_COMPILE=${CROSS_COMPILE:-aarch64-linux-gnu-} ;;
    *) exit 2 ;;
esac
mkdir -p "$obj"
make -C "$src" O="$obj" ARCH="$arch" "$preset"
"$src/scripts/config" --file "$obj/.config" -d DEBUG_INFO_NONE -e DEBUG_INFO_DWARF4 \
  -e DEBUG_INFO_REDUCED -e FTRACE -e SCHEDSTATS -e FUNCTION_TRACER -e DYNAMIC_FTRACE -e FUNCTION_PROFILER \
  -d FUNCTION_GRAPH_TRACER -e FTRACE_SYSCALLS -e TRACEPOINTS -e DEBUG_FS \
  -e KUNIT -e RUNTIME_TESTING_MENU -e TEST_SORT -e STRING_KUNIT_TEST \
  -e STRING_HELPERS_KUNIT_TEST -e CPUMASK_KUNIT_TEST -e LIST_KUNIT_TEST \
  -e HASHTABLE_KUNIT_TEST -e CMDLINE_KUNIT_TEST -e RATIONAL_KUNIT_TEST \
  -e MEMCPY_KUNIT_TEST -e RESOURCE_KUNIT_TEST -e SYSCTL_KUNIT_TEST
make -C "$src" O="$obj" ARCH="$arch" olddefconfig
for key in BLK_DEV_INITRD DEVTMPFS PROC_FS SYSFS TMPFS FUNCTION_PROFILER DYNAMIC_FTRACE SCHEDSTATS DEBUG_INFO_DWARF4 EXT4_FS VIRTIO_BLK KUNIT;do
    grep -qx "CONFIG_$key=y" "$obj/.config" || { echo "missing $key"; exit 1; }
done
