#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Only run on the isolated tree left after boot_profile.sh.
set -euo pipefail
src=$1
obj=$2
lab=$(cd "$(dirname "$0")/.." && pwd)
images=$3
cmp "$src/lib/sort.c" "$lab/src/adaptive.c"
cmp "$src/lib/sort_lab.c" "$lab/src/sort_lab.c"
cmp "$src/include/linux/sort.h" "$lab/src/original-sort.h"
cp "$lab/src/original.c" "$src/lib/sort.c"
patch --batch --fuzz=0 -d "$src" -p1 < "$lab/patches/targeted.patch"
patch --batch --fuzz=0 -d "$src" -p1 < "$lab/patches/target-tests.patch"
cmp "$src/lib/sort.c" "$lab/src/targeted.c"
cmp "$src/lib/sort_lab_hint.c" "$lab/src/sort_lab_hint.c"
cmp "$src/include/linux/sort.h" "$lab/src/targeted-sort.h"
make -C "$src" ARCH=x86_64 O="$obj" -j4 bzImage > "$images/targeted.build" 2>&1 || {
    tail -n40 "$images/targeted.build" >&2
    exit 1
}
mkdir -p "$lab/bin/targeted"
cp "$obj/arch/x86/boot/bzImage" "$obj/lib/sort.o" "$lab/bin/targeted/"
cp "$obj/vmlinux" "$images/targeted"
log=$lab/logs/targeted.txt
bash "$lab/tools/boot.sh" "$lab/bin/targeted/bzImage" "$log"
grep -Eq '^ok [0-9]+ sort_hint_evidence' "$log"
cmp <(grep '^SORTLAB ' "$log") <(grep '^SORTLAB ' "$lab/logs/original.txt")
cmp <(sed -n 's/^SORTHINT /SORTLAB /p' "$log") <(grep '^SORTLAB ' "$lab/logs/adaptive.txt")
echo 'Both paths reproduced every comparator and custom-swap count.'
