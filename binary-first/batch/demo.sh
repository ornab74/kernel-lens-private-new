#!/bin/sh
set -eu
cd "$(dirname "$0")"
sha256sum -c SHA256SUMS
work=$(mktemp -d ./many-filters-XXXXXXXX)
./proof-batch < example.txt > "$work/programs.tar"
cmp example.tar "$work/programs.tar"
tar --extract --file="$work/programs.tar" --directory="$work" --no-same-owner
cmp "$work/filter-001" ../lanes/example-vector
for n in 001 002 003 004
do
    "$work/filter-$n" < ../lab/example/ramp.u8 > "$work/$n.u8"
    cmp "expected-$n.u8" "$work/$n.u8"
    printf '%s/filter-%s passed\n' "$work" "$n"
done
