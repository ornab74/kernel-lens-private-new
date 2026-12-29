#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
image=$1
log=$2
firmware=${QEMU_DATA:-/usr/share/qemu}
mkdir -p "$(dirname "$log")"
timeout 100 qemu-system-x86_64 -nodefaults -no-user-config -display none -monitor none \
    -serial stdio -nic none -no-reboot -machine pc,accel=tcg -cpu max -smp 1 -m 384M \
    -L "$firmware" -bios "$firmware/qboot.rom" -kernel "$image" \
    -append "console=ttyS0,115200 earlyprintk=serial,ttyS0,115200 kunit.enable=1 kunit_shutdown=reboot loglevel=7 panic=1" >"$log" 2>&1
if grep -Eq 'not ok |Kernel panic|BUG:|WARNING:|Oops:' "$log"; then tail -n40 "$log"; exit 1; fi
grep -Eq 'ok [0-9]+ lib_sort' "$log"
grep -Eq 'ok [0-9]+ sort_evidence' "$log"
test "$(grep -c 'SORTLAB ' "$log")" = 592
echo "Passed $image with 592 rows x 3 modes"
