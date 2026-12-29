#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
here=$(cd "$(dirname "$0")/.." && pwd)
dest=$1
mkdir -p "$dest"
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
builds=(original monotone ascending guarded control_o2 confirm_o2)
if [[ "${2:-full}" != pilot ]]; then builds+=(adaptive adaptive_o2); fi
for name in "${builds[@]}"; do
    obj=$here/bin/$name/sort.o
    [ -z "$(nm -u "$obj")" ] || { echo "Expected self-contained object" >&2; exit 1; }
    objcopy --redefine-sym sort="$name"_sort --redefine-sym sort_r="$name"_sort_r \
       "$obj" "$tmp/$name.o"
    objcopy -O binary --only-section=.text "$obj" "$tmp/before"
    objcopy -O binary --only-section=.text "$tmp/$name.o" "$tmp/after"
    cmp "$tmp/before" "$tmp/after"
    printf 'BUILD(%s)\n' "$name" >> "$tmp/builds.h"
done
gcc -std=gnu11 -Wall -Wextra -Werror -O2 -fno-pie -no-pie -I"$tmp" \
    "$here/tools/native.c" "$tmp"/*.o -o "$tmp/native"
cpu=$(python3 -c 'import os; print(min(os.sched_getaffinity(0)))')
taskset -c "$cpu" "$tmp/native" > "$dest/timings.csv" 2> "$dest/correctness.txt"
cat "$dest/correctness.txt"
python3 "$here/tools/summarize.py" "$dest"
