#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Replicate only the ancillary Open Firmware fixture. Never install a kernel.
set -euo pipefail
if (( $# != 3 )); then
    echo 'Use replay.sh /path/to/linux-6.12.123 /path/to/objects /new/output' >&2
    exit 2
fi
here=$(cd -- "$(dirname -- "$0")" && pwd)
src=$(realpath "$1")
mkdir -p -- "$2"
obj=$(realpath "$2")
mkdir -- "$3"
out=$(realpath "$3")
export KBUILD_BUILD_VERSION=1 KBUILD_BUILD_USER=lab KBUILD_BUILD_HOST=offline
export KBUILD_BUILD_TIMESTAMP="2026-12-24 00:00:00 UTC"
export LC_ALL=C TZ=UTC
image="$obj/arch/arm64/boot/Image"
if [[ ! -f "$image" ]]; then
    test ! -f "$obj/.config" || cmp "$here/arm64.config" "$obj/.config"
    cp "$here/arm64.config" "$obj/.config"
    kbuild=(make -C "$src" O="$obj" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu-)
    "${kbuild[@]}" olddefconfig
    "${kbuild[@]}" -j"${JOBS:-2}" Image
fi
cmp "$here/arm64.config" "$obj/.config"
(cd "$(dirname "$image")" && sha256sum Image) | tee "$out/Image.sha256"
if ! cmp -s "$here/Image.sha256" "$out/Image.sha256"; then
    echo "The image differs from the lab build. This is a new comparison." >&2
fi
qemu=(qemu-system-aarch64 -nodefaults -no-user-config -display none -monitor none -nic none
      -cpu cortex-a72 -smp 1 -m 1024M -device pci-testdev,addr=02.0)
if [[ -n "${QEMU_DATA:-}" ]]; then qemu+=(-L "$QEMU_DATA"); fi
vm="virt,accel=tcg,gic-version=3"
"${qemu[@]}" -machine "$vm,dumpdtb=$out/board.dtb"
"$obj/scripts/dtc/dtc" -I dts -O dtb -o "$out/device.dtbo" "$here/pcitest.dtso"
"$obj/scripts/dtc/fdtoverlay" -i "$out/board.dtb" -o "$out/with-device.dtb" "$out/device.dtbo"
for variant in generic described; do
    tree=()
    result='380 passed, 3 failed'
    if [[ "$variant" == described ]]; then
        tree=(-dtb "$out/with-device.dtb")
        result='388 passed, 0 failed'
    fi
    log="$out/$variant.txt"
    timeout 400 "${qemu[@]}" -serial stdio -no-reboot -machine "$vm" \
      -kernel "$image" -rtc base=2026-12-24T00:00:00,clock=vm "${tree[@]}" \
      -append 'console=ttyAMA0,115200 panic=1 kunit.enable=1 kunit_shutdown=reboot loglevel=8' \
      >"$log" 2>&1
    sed 's/\r$//' "$log" >"$out/$variant.normalized"
    perl "$src/scripts/dtc/of_unittest_expect" "$out/$variant.normalized" \
       >"$out/$variant-summary.txt" 2>&1
    grep -F "### dt-test ### end of unittest - $result" "$log"
    awk '/^# Totals:/ {split($3,x,":"); if ($4!="fail:0" || $5!="skip:0") exit 1; total+=x[2]; n++}
         END {if (total!=93 || n!=5) exit 1; print "KUnit",total,"passes in",n,"suites"}' "$log"
    grep -E '^\*\*     (EXPECT not found|missing EXPECT begin|unittest FAIL)' "$out/$variant-summary.txt"
done
echo "Inspect both auxiliary message reports. Matching in-kernel totals do not clear those diagnostics."
