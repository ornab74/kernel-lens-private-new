#!/bin/sh
# Run from a trusted copy on Linux x86-64. No compiler or Python required.
set -eu
cd "$(dirname "$0")"
sha256sum -c PROGRAMS.sha256
work=$(mktemp -d ./proof-demo-XXXXXXXX)
printf 'Created %s\n' "$work"
./hello-proof-native
for writer in brain join factory
do
    program="$work/$writer"
    "./proof-$writer" < example/response.u8 > "$program"
    if [ "$writer" = brain ]
    then
        cmp "$program" example/predicted
    fi
    chmod 700 "$program"
    "$program" < example/ramp.u8 > "$program.gray"
    cmp "$program.gray" example/response.u8
    printf '%s generated %s bytes. All 256 values matched.\n' "$writer" "$(wc -c < "$program")"
done
printf 'The neural writer reproduced example/predicted exactly.\n'
