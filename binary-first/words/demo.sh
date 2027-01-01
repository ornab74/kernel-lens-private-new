#!/bin/sh
set -eu
cd "$(dirname "$0")"
sha256sum -c SHA256SUMS
work=$(mktemp -d ./text-filter-XXXXXXXX)
printf 'Request: '
cat example.txt
./proof-words < example.txt > "$work/filter"
cmp "$work/filter" example-filter
chmod 700 "$work/filter"
"$work/filter" < ../lab/example/ramp.u8 > "$work/pixels.u8"
cmp "$work/pixels.u8" expected.u8
printf 'All 256 outputs matched. Wrote %s/filter\n' "$work"
printf 'The arithmetic bytes follow.\n'
od -An -j514 -N10 -tx1 "$work/filter"
