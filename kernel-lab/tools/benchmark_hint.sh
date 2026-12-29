#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
here=$(cd "$(dirname "$0")/.." && pwd)
dest=$1
mkdir -p "$dest"
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
original=$here/bin/original/sort.o
target=$here/bin/targeted/sort.o
objcopy --redefine-sym sort=original_sort --redefine-sym sort_r=original_sort_r \
    "$original" "$tmp/original.o"
objcopy --redefine-sym sort=ordinary_sort --redefine-sym sort_nearly_sorted=targeted_sort \
    "$target" "$tmp/targeted.o"
for name in original targeted; do
    objcopy --only-section=.text -O binary "$here/bin/$name/sort.o" "$tmp/orig"
    objcopy --only-section=.text -O binary "$tmp/$name.o" "$tmp/after"
    cmp "$tmp/orig" "$tmp/after"
done
printf 'BUILD(original)\nBUILD(ordinary)\nBUILD(targeted)\n' > "$tmp/builds.h"
flags=(-std=gnu11 -Wall -Wextra -Werror -O2 -fno-pie -no-pie)
gcc "${flags[@]}" -I"$tmp" "$here/tools/native.c" "$tmp/original.o" "$tmp/targeted.o" -o "$tmp/test"
cpu=$(python3 -c 'import os; print(min(os.sched_getaffinity(0)))')
taskset -c "$cpu" "$tmp/test" > "$dest/timings.csv" 2> "$dest/correctness.txt"
cat "$dest/correctness.txt"
python3 "$here/tools/summarize.py" "$dest"
for sym in sort_r sort_r_nearly_sorted; do
    gcc "${flags[@]}" -Dsort_r="$sym" "$here/tools/boundary.c" "$target" -o "$tmp/check"
    printf '%s ' "$sym"
    "$tmp/check"
done > "$dest/boundary.txt"
cat "$dest/boundary.txt"
