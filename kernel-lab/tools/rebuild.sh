#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Build in a newly created directory only. Never installs a kernel or a module.
set -euo pipefail
if [ "$#" != 2 ]; then
    echo 'Usage: bash tools/rebuild.sh /path/linux-6.12.123.tar.xz /new/empty-build-dir' >&2
    exit 2
fi
tarball=$(realpath "$1")
work=$(realpath -m "$2")
project=$(cd "$(dirname "$0")/.." && pwd)
for tool in gcc ld make bison flex bc perl python3 xz gzip tar patch objcopy nm \
            readelf objdump addr2line qemu-system-x86_64 taskset; do
    command -v "$tool" >/dev/null
done
printf '%s  %s\n' 392e4f76ff9c70efabf4dc6d35ed340934b8b8c58e1c02fe8e19c53d842d37d5 "$tarball" | sha256sum -c -
mkdir "$work"
lab=$work/lab
src=$work/linux-6.12.123
obj=$work/object
mkdir -p "$lab"/{bin,models,results,logs} "$obj" "$work/images"
cp -R "$project"/{tools,web,src,config,patches,tests,LICENSES,examples,COPYING,GPL-2.0,Linux-syscall-note} "$lab/"
for file in ask.js requirements.txt README.md METHODS.md CHANGES.md; do
    if [ -f "$project/$file" ]; then cp "$project/$file" "$lab/"; fi
done
tar -C "$work" -xJf "$tarball"
cmp "$src/lib/sort.c" "$lab/src/original.c"
patch --batch -d "$src" -p1 < "$lab/patches/evidence.patch"
cmp "$src/lib/sort_lab.c" "$lab/src/sort_lab.c"
export KBUILD_BUILD_USER=lab KBUILD_BUILD_HOST=offline KBUILD_BUILD_VERSION=1
export KBUILD_BUILD_TIMESTAMP='2026-12-24 00:00:00 UTC'
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
cp "$lab/config/x86_64.config" "$obj/.config"
make -C "$src" O="$obj" ARCH=x86_64 olddefconfig > "$work/config.log"
cp "$obj/.config" "$lab/config/x86_64.config"
build_and_boot() {
    local name=$1 variant=$2
    shift 2
    cp "$lab/src/original.c" "$src/lib/sort.c"
    if [ "$variant" != original ]; then
        patch --batch -d "$src" -p1 < "$lab/patches/$variant.patch"
    fi
    cmp "$src/lib/sort.c" "$lab/src/$variant.c"
    mkdir -p "$lab/bin/$name"
    if ! make -C "$src" ARCH=x86_64 O="$obj" -j"${JOBS:-4}" "$@" bzImage > "$work/$name.build" 2>&1; then
        tail -n40 "$work/$name.build" >&2
        return 1
    fi
    cp "$obj/arch/x86/boot/bzImage" "$obj/lib/sort.o" "$lab/bin/$name/"
    cp "$obj/vmlinux" "$work/images/$name"
    bash "$lab/tools/boot.sh" "$lab/bin/$name/bzImage" "$lab/logs/$name.txt"
}
for name in original ascending monotone guarded; do build_and_boot "$name" "$name"; done
python3 "$lab/tools/train.py"
selected=$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["selected"])' "$lab/models/selection.json")
if [ "$selected" != monotone ]; then
    echo "Reproduced selection differs ($selected). Review the measurements before labeling the confirmation builds." >&2
    exit 1
fi
build_and_boot control_o2 original CFLAGS_sort.o=-O2
build_and_boot confirm_o2 "$selected" CFLAGS_sort.o=-O2
build_and_boot adaptive_o2 adaptive CFLAGS_sort.o=-O2
build_and_boot adaptive adaptive
bash "$lab/tools/boundary.sh" > "$lab/results/boundary.txt"
bash "$lab/tools/benchmark.sh" "$lab/results/pilot" pilot
bash "$lab/tools/benchmark.sh" "$lab/results"
python3 "$lab/tools/collect.py"
python3 "$lab/tools/learn.py"
python3 "$lab/tools/audit.py"
python3 "$lab/tools/refine.py"
bash "$lab/tools/boot_profile.sh" "$work"
bash "$lab/tools/build_hint.sh" "$src" "$obj" "$work/images"
bash "$lab/tools/benchmark_hint.sh" "$lab/results/target"
python3 "$lab/tools/routing.py"
python3 "$lab/tools/archive_workload.py" "$tarball"
python3 "$lab/tools/index.py" "$src" "$work/images"
python3 "$lab/tools/app.py"
echo "Completed isolated build in $lab"
