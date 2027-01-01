#!/bin/sh
set -eu
cd "$(dirname "$0")"
sha256sum -c SHA256SUMS
work=$(mktemp -d ./wide-filter-XXXXXXXX)
printf 'Request: '
cat ../words/example.txt
../words/proof-words < ../words/example.txt > "$work/scalar"
cmp "$work/scalar" ../words/example-filter
./proof-lanes < "$work/scalar" > "$work/filter"
cmp "$work/filter" example-vector
chmod 700 "$work/filter"
"$work/filter" < ../lab/example/ramp.u8 > "$work/pixels.u8"
cmp "$work/pixels.u8" ../words/expected.u8
printf 'All 256 pixels matched. Wrote %s/filter\n' "$work"
printf 'Vector function, from byte 768 to the end of the program\n'
od -An -j768 -tx1 "$work/filter"
