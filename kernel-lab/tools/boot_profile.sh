#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Run after a full isolated rebuild. This is diagnostic instrumentation only.
set -euo pipefail
work=$(realpath "$1")
lab=$work/lab
src=$work/linux-6.12.123
obj=$work/object
here=$(cd "$(dirname "$0")/.." && pwd)
cmp "$here/src/adaptive.c" "$src/lib/sort.c"
cmp "$here/src/sort_lab.c" "$src/lib/sort_lab.c"
export KBUILD_BUILD_USER=lab KBUILD_BUILD_HOST=offline KBUILD_BUILD_VERSION=1
export KBUILD_BUILD_TIMESTAMP='2026-12-24 00:00:00 UTC'
mkdir -p "$lab/logs/profile"
copy_back() { cp "$here/src/adaptive.c" "$src/lib/sort.c"; }
trap copy_back EXIT
for variant in original adaptive; do
    python3 "$here/tools/boot_profile.py" "$variant" > "$src/lib/sort.c"
    make -C "$src" O="$obj" ARCH=x86_64 -j4 bzImage > "$work/profile-$variant.build" 2>&1
    for run in 1 2 3; do
        log=$lab/logs/profile/$variant-$run.txt
        bash "$here/tools/boot.sh" "$obj/arch/x86/boot/bzImage" "$log"
        grep '^SORTBOOT ' "$log"
        cmp <(grep '^SORTLAB ' "$lab/logs/$variant.txt") <(grep '^SORTLAB ' "$log")
    done
done
copy_back
trap - EXIT
make -C "$src" O="$obj" ARCH=x86_64 -j4 bzImage > "$work/profile-restored.build" 2>&1
cmp "$obj/arch/x86/boot/bzImage" "$lab/bin/adaptive/bzImage"
