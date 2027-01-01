#!/bin/sh
set -eu
cd "$(dirname "$0")"
sha256sum -c SHA256SUMS
(cd ../batch && sha256sum -c SHA256SUMS)
check_example() {
  cat ../batch/expected-001.u8 ../batch/expected-002.u8 \
      ../batch/expected-003.u8 ../batch/expected-004.u8
  ../batch/proof-batch < ../batch/example.txt
}
check_example | ./proof-check
printf '%s\n' 'All four requested curves matched. No generated filter was run.'
status=0
{
  cat ../batch/expected-002.u8 ../batch/expected-001.u8 \
      ../batch/expected-003.u8 ../batch/expected-004.u8
  ../batch/proof-batch < ../batch/example.txt
} | ./proof-check || status=$?
test "$status" = 2
printf '%s\n' 'Swapping the first two requests was rejected.'
