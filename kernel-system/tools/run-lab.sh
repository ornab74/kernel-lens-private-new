#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Run one phase in the replay directory created by fresh.py.
set -euo pipefail
TOOLS=$(cd "$(dirname "$0")" && pwd)
LAB=$(dirname "$TOOLS")
WORK=$(dirname "$LAB")
cd "$WORK"
archive="$WORK/linux-6.12.123.tar.gz"
if ! test -f "$archive";then archive="$WORK/linux-6.12.123.tar.xz";fi
test -f "$archive" && test "$(basename "$LAB")" = lab ||
    { echo "Use fresh.py first";exit 1; }
export KBUILD_BUILD_TIMESTAMP="2026-12-24 00:00:00 UTC" KBUILD_BUILD_USER=lab
export KBUILD_BUILD_HOST=offline KBUILD_BUILD_VERSION=1
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$TOOLS"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
jobs=$(nproc)
if test "$jobs" -gt 8;then jobs=8;fi
if test -n "${JOBS:-}";then jobs=$JOBS;fi
source_tree="$WORK/linux-6.12.123"
host="$WORK/host/local/usr"
export PATH="$host/bin:$PATH"
export LD_LIBRARY_PATH="$host/lib/x86_64-linux-gnu" LIBRARY_PATH="$host/lib/x86_64-linux-gnu"
export C_INCLUDE_PATH="$host/include" QEMU_DATA="$host/share/qemu"
export M4="$host/bin/m4" BISON_PKGDATADIR="$host/share/bison"
export KERNEL_LENS_GCC_HEADERS="$WORK/gcc-headers/local"
arm_tools(){
    export PATH="$WORK/cross/local/usr/bin:$PATH"
    export LD_LIBRARY_PATH="$WORK/cross/local/usr/lib/x86_64-linux-gnu:$LD_LIBRARY_PATH"
}
build(){
    python3 "$TOOLS/build.py" "$source_tree" "$WORK/objects" "$1" "$WORK/images" -j "$jobs"
}
trial(){
    local image=bzImage
    case "$1" in arm*) image=Image ;; esac
    python3 "$TOOLS/run.py" "$LAB/builds/$1/$image" "$WORK/$2" "$LAB/logs/$3" "$4" \
        --timeout 5400 "${@:5}"
}
profile(){
    trial "$1" "$2" "$1/profile" profile
    python3 "$TOOLS/fields.py" "$LAB/builds/$1" "$LAB/logs/$1/profile" "$LAB/results/$1"
}
audit(){
    trial "$1" "$2" "validation/$1" audit --cpus 2
}
guest(){
    python3 "$TOOLS/guest.py" "$source_tree" "$WORK/$1" --prefix "$WORK/extras/local" \
        --busybox "$host/bin/busybox" "${@:3}"
    cp "$WORK/$1/runtime.json" "$LAB/config/$2"
}
case "${1:-help}" in
    inputs)
        python3 "$TOOLS/packages.py" "$LAB/config/debian-host.json" host
        python3 "$TOOLS/packages.py" "$LAB/config/debian-extras.json" extras
        if ! test -e "$source_tree";then tar -xf "$archive";fi
        python3 -c 'from provenance import ROOT,check;from pathlib import Path;check(Path("linux-6.12.123"),ROOT/"config/release.json.gz",[])'
        guest ordinary runtime.json
        cp ordinary/manifest.json "$LAB/config/"
        guest audit audit-runtime.json --audit
        guest coverage coverage-runtime.json --coverage ;;
    base)
        build base
        trial base ordinary base/kunit kunit
        for i in 01 02 03 04;do trial base ordinary base/m$i measure;done
        profile base ordinary
        audit base audit
        python3 "$TOOLS/learn.py" base
        python3 "$TOOLS/storage.py" base --runtime ordinary ;;
    screen)
        for name in mib digits smaps batch filemap;do
            build "$name"
            trial "$name" ordinary "$name/kunit" kunit
            python3 "$TOOLS/screen.py" ordinary "$name"
            profile "$name" ordinary
            if test "$name" = digits;then
                python3 "$LAB/tests/decimal_cases.py" "$source_tree" > "$LAB/results/digits/decimal.json"
            fi
            audit "$name" audit
            python3 "$TOOLS/learn.py" "$name"
        done ;;
    stack)
        python3 "$TOOLS/stack.py" stack mib digits smaps batch filemap
        build stack
        trial stack ordinary stack/kunit kunit
        python3 "$TOOLS/confirm.py" stack ordinary
        profile stack ordinary
        python3 "$LAB/tests/decimal_cases.py" "$source_tree" --candidate "$LAB/builds/stack/source/fs/seq_file.c" > "$LAB/results/stack/decimal.json"
        python3 "$LAB/tests/network_format.py" "$source_tree" > "$LAB/results/stack/network.json"
        audit stack audit
        python3 "$TOOLS/learn.py" stack ;;
    exporter)
        python3 "$TOOLS/packages.py" "$LAB/config/exporter-packages.json" exporter
        guest new-app exporter-runtime.json --exporter "$WORK/exporter/local/usr/bin/prometheus-node-exporter"
        guest exporter-cov exporter-coverage-runtime.json --coverage --exporter "$WORK/exporter/local/usr/bin/prometheus-node-exporter"
        cp exporter-cov/manifest.json "$LAB/config/exporter-coverage-manifest.json"
        cp new-app/manifest.json "$LAB/config/exporter-manifest.json"
        python3 "$TOOLS/exporter.py" new-app profile reference freeze measure evaluate ;;
    coverage)
        python3 "$TOOLS/coverage_run.py" "$source_tree" gcov "$WORK" coverage kunit train panel --build -j "$jobs"
        python3 "$TOOLS/notes.py" --capture gcov --source "$source_tree"
        python3 "$TOOLS/learn.py" coverage ;;
    guided)
        python3 "$TOOLS/feedback.py" "$source_tree" guided images feedback-reports -j "$jobs"
        trial guided ordinary guided/kunit kunit
        python3 "$TOOLS/screen.py" ordinary guided
        profile guided ordinary
        audit guided audit
        python3 "$TOOLS/learn.py" guided ;;
    locality)
        python3 "$TOOLS/policy.py"
        python3 "$TOOLS/feedback.py" "$source_tree" guided images locality-reports --key locality -j "$jobs"
        trial locality ordinary locality/kunit kunit
        python3 "$TOOLS/screen.py" ordinary locality
        profile locality ordinary
        audit locality audit
        python3 "$TOOLS/learn.py" locality
        python3 "$TOOLS/applications.py" applications freeze measure evaluate --key locality
        python3 "$TOOLS/monitoring.py" locality new-app freeze measure evaluate ;;
    applications)
        python3 "$TOOLS/packages.py" "$LAB/config/application-packages.json" services
        guest applications applications-runtime.json --applications "$WORK/services/local" --headers "$WORK/objects"
        cp applications/manifest.json "$LAB/config/applications-manifest.json"
        guest applications-cov applications-coverage-runtime.json --coverage --applications "$WORK/services/local" --headers "$WORK/objects"
        cp applications-cov/manifest.json "$LAB/config/applications-coverage-manifest.json"
        python3 "$TOOLS/applications.py" applications profile reference freeze measure evaluate ;;
    arm64)
        python3 "$TOOLS/packages.py" "$LAB/config/debian-compiler.json" cross
        python3 "$TOOLS/packages.py" "$LAB/config/debian-arm64.json" arm-users
        arm_tools
        python3 "$TOOLS/transfer.py" configure
        guest armguest arm-runtime.json --arm64-root "$WORK/arm-users/local" --sysroot "$WORK/cross/local"
        cp armguest/manifest.json "$LAB/config/arm-manifest.json"
        guest armaudit arm-audit-runtime.json --arm64-root "$WORK/arm-users/local" --sysroot "$WORK/cross/local" --audit
        for k in armbase armstack;do
            python3 "$TOOLS/build.py" "$source_tree" "$WORK/armobjects" "$k" images -j "$jobs"
            if test "$k" = armstack;then
                python3 "$TOOLS/components_map.py" "$k" "$WORK/armobjects"
                python3 "$TOOLS/linked_inputs.py" "$k" "$WORK/armobjects"
            fi
            trial "$k" armguest "$k/kunit" kunit
            if test "$k" = armbase;then
                python3 "$TOOLS/transfer.py" baselines armguest
            else
                python3 "$TOOLS/transfer.py" measure armguest
            fi
            profile "$k" armguest
            audit "$k" armaudit
            python3 "$TOOLS/learn.py" "$k"
        done ;;
    fieldmix)
        if ! test -f "$LAB/models/pairwrite/screen.json";then
            echo "No separator screen in this replay. Skipping composition."
            exit 0
        fi
        python3 "$TOOLS/mix_study.py" design
        if python3 -c 'import sys,json;sys.exit(not json.load(open(sys.argv[1]))["selected"])' "$LAB/models/fieldmix/selection.json"; then
            for phase in plan one train test; do
                python3 "$TOOLS/host_mix.py" "$phase"
            done
            python3 "$TOOLS/host_mix.py" verify --rebuild
            python3 "$TOOLS/experiment.py" fieldmix "$LAB/config/fieldmix.json" "$source_tree" objects images ordinary audit source-cache --workers 2 -j "$jobs"
        fi ;;
    experiment|preview-edit|finish-edit)
        test "$#" = 3 || { echo "Specify a new build name and a JSON description using an absolute path"; exit 2; }
        extra=()
        case "$1" in
            preview-edit) extra=(--preview) ;;
            finish-edit) extra=(--finish) ;;
        esac
        python3 "$TOOLS/experiment.py" "$2" "$3" "$source_tree" objects images ordinary audit source-cache --workers 2 -j "$jobs" "${extra[@]}" ;;
    vmlookup)
        python3 "$TOOLS/experiment.py" vmlookup "$LAB/config/round2.json" "$source_tree" objects images ordinary audit source-cache --workers 2 -j "$jobs" ;;
    tuned)
        selected=$(python3 "$TOOLS/select_final.py")
        if test "$selected" = stack;then
            echo "Original selection retained"
            exit 0
        fi
        if test "$selected" = source;then
            build tuned
        else
            python3 "$TOOLS/packages.py" "$LAB/config/debian-gcc-headers.json" gcc-headers
            if test "$selected" = locality; then
                python3 "$TOOLS/object_control.py" locality guided --before
            fi
            python3 "$TOOLS/feedback.py" "$source_tree" guided images tuned-reports --key tuned -j "$jobs"
            if test "$selected" = locality; then
                python3 "$TOOLS/object_control.py" tuned guided
            fi
        fi
        trial tuned ordinary tuned/kunit kunit
        python3 "$TOOLS/confirm.py" tuned ordinary
        profile tuned ordinary
        audit tuned audit
        python3 "$TOOLS/storage.py" tuned --runtime ordinary
        python3 "$TOOLS/learn.py" tuned
        python3 "$TOOLS/applications.py" applications freeze measure evaluate --key tuned
        python3 "$TOOLS/monitoring.py" tuned new-app freeze measure evaluate ;;
    refresh)
        if ! python3 -c 'from surface import ROOT,read; raise SystemExit(0 if read(ROOT/"models/selection.json")["compiler"] else 1)';then
            echo "No compiler policy selected. The profile refresh does not apply."
            exit 0
        fi
        python3 "$TOOLS/refresh.py" "$WORK" "$source_tree" coverage instrument collect register build -j "$jobs"
        trial adapted ordinary adapted/kunit kunit
        python3 "$TOOLS/confirm.py" adapted ordinary
        profile adapted ordinary
        audit adapted audit
        python3 "$TOOLS/storage.py" adapted --runtime ordinary
        python3 "$TOOLS/learn.py" adapted
        python3 "$TOOLS/applications.py" applications freeze measure evaluate --key adapted
        python3 "$TOOLS/monitoring.py" adapted new-app freeze measure evaluate ;;
    noentry)
        if ! python3 -c 'from surface import ROOT,read; raise SystemExit(0 if read(ROOT/"models/selection.json")["compiler"] else 1)';then
            echo "No compiler policy selected. The entry control does not apply."
            exit 0
        fi
        python3 "$TOOLS/noentry.py" configure "$WORK"
        python3 "$TOOLS/build.py" "$source_tree" plain-objects plainbase images -j "$jobs"
        python3 "$TOOLS/noentry.py" proof "$WORK"
        trial plainbase ordinary plainbase/kunit kunit
        python3 "$TOOLS/noentry.py" calibrate "$WORK" --runtime ordinary
        audit plainbase audit
        python3 "$TOOLS/learn.py" plainbase
        python3 "$TOOLS/noentry.py" compile "$WORK" --source "$source_tree" -j "$jobs"
        trial plainopt ordinary plainopt/kunit kunit
        python3 "$TOOLS/noentry.py" measure "$WORK" --runtime ordinary
        audit plainopt audit
        python3 "$TOOLS/learn.py" plainopt
        python3 "$TOOLS/entryapps.py" applications applications freeze measure evaluate
        python3 "$TOOLS/entryapps.py" exporter new-app freeze measure evaluate
        python3 "$TOOLS/entryapps.py" postgres db freeze measure evaluate ;;
    postgres)
        python3 "$TOOLS/packages.py" "$LAB/config/debian-postgres.json" pg-tools
        guest db postgres-runtime.json --postgres "$WORK/pg-tools/local"
        cp db/manifest.json "$LAB/config/postgres-manifest.json"
        guest db-cov postgres-coverage-runtime.json --coverage --postgres "$WORK/pg-tools/local"
        cp db-cov/manifest.json "$LAB/config/postgres-coverage-manifest.json"
        python3 "$TOOLS/postgres.py" db reference freeze measure evaluate ;;
    wide)
        python3 "$TOOLS/transfer.py" configure --wide
        for k in broadbase broadstack;do
            python3 "$TOOLS/build.py" "$source_tree" "$WORK/broad-objects" "$k" images -j "$jobs"
            python3 "$TOOLS/components_map.py" "$k" "$WORK/broad-objects"
            python3 "$TOOLS/linked_inputs.py" "$k" "$WORK/broad-objects"
            trial "$k" ordinary "$k/kunit" kunit
            if test "$k" = broadbase;then
                python3 "$TOOLS/transfer.py" baselines ordinary --wide
            else
                python3 "$TOOLS/transfer.py" measure ordinary --wide
            fi
            profile "$k" ordinary
            audit "$k" audit
            python3 "$TOOLS/modules.py" "$k" --busybox "$host/bin/busybox"
            python3 "$TOOLS/storage.py" "$k" --runtime ordinary
            if test "$k" = broadbase;then
                python3 "$TOOLS/schema_probe.py" base broadbase --runtime ordinary --source "$source_tree"
            else
                python3 "$TOOLS/schema_probe.py" "$k" --runtime ordinary
            fi
            python3 "$TOOLS/learn.py" "$k"
            if test "$k" = broadbase;then
                python3 "$TOOLS/zpages_check.py" "$source_tree"
                python3 "$TOOLS/zramdata.py" --source "$source_tree" --prefix "$WORK/extras/local"
                python3 "$TOOLS/build.py" "$source_tree" "$WORK/broad-objects" zpages images -j "$jobs"
                python3 -c 'from components_map import capture;from pathlib import Path;capture("zpages",Path("broad-objects"))'
                python3 "$TOOLS/linked_inputs.py" zpages "$WORK/broad-objects"
                trial zpages ordinary zpages/kunit kunit
            fi
        done ;;
    wide-opt)
        python3 "$TOOLS/broad_coverage.py" "$WORK" "$source_tree" coverage generate capture measure produce --pilot -j "$jobs"
        python3 "$TOOLS/learn.py" broadpilot
        python3 "$TOOLS/broad_coverage.py" "$WORK" "$source_tree" coverage generate capture measure produce -j "$jobs"
        python3 "$TOOLS/learn.py" broadcov
        python3 "$TOOLS/wideopt.py" build "$WORK" "$source_tree" -j "$jobs"
        python3 "$TOOLS/linked_inputs.py" broadopt "$WORK/broad-objects"
        trial broadopt ordinary broadopt/kunit kunit
        python3 "$TOOLS/transfer.py" measure ordinary --wide --optimized
        profile broadopt ordinary
        audit broadopt audit
        python3 "$TOOLS/modules.py" broadopt --busybox "$host/bin/busybox"
        python3 "$TOOLS/storage.py" broadopt --runtime ordinary
        python3 "$TOOLS/schema_probe.py" broadopt --runtime ordinary
        python3 "$TOOLS/learn.py" broadopt
        python3 "$TOOLS/entryapps.py" applications applications freeze measure evaluate --wide
        python3 "$TOOLS/entryapps.py" exporter new-app freeze measure evaluate --wide
        python3 "$TOOLS/entryapps.py" postgres db freeze measure evaluate --wide ;;
    zram)
        python3 "$TOOLS/native_pages.py" --source "$source_tree"
        python3 "$TOOLS/zramstudy.py" "$WORK/zram-guest" check freeze measure \
            --busybox "$host/bin/busybox" --counter "$WORK/ordinary/counter.so"
        python3 "$TOOLS/zdrive.py" --runtime "$WORK/ordinary" --prefix "$WORK/extras/local"
        python3 "$TOOLS/learn.py" zpages ;;
    joint)
        python3 "$TOOLS/joint_build.py" "$source_tree" "$WORK" -j "$jobs"
        trial joint ordinary joint/kunit kunit
        python3 "$TOOLS/joint_study.py" --runtime "$WORK/ordinary" -j 2
        python3 "$TOOLS/learn.py" joint ;;
    counters)
        python3 "$TOOLS/report_samples.py" --runtime "$WORK/ordinary"
        python3 "$TOOLS/native_counters.py" train
        python3 "$TOOLS/native_counters.py" test
        python3 "$TOOLS/native_counters.py" verify --rebuild ;;
    counter-kernels)
        qualify=$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["decision"]["investigate"])' "$LAB/results/counter-native.json")
        if [[ "$qualify" == True ]]; then
            python3 "$TOOLS/formatter_transfer.py" policy
            flags=(--source "$source_tree" --objects objects --images images --runtime ordinary --audit audit -j "$jobs")
            python3 "$TOOLS/format_build.py" pairwrite build kunit screen profile learn repeat "${flags[@]}"
            python3 "$TOOLS/entry_scope.py" design
            python3 "$TOOLS/entry_scope.py" probe --runtime ordinary
            python3 "$TOOLS/format_build.py" reportpair build kunit probe screen profile learn repeat "${flags[@]}"
            python3 "$TOOLS/formatter_transfer.py" confirm --runtime ordinary -j 2
            python3 "$TOOLS/entry_scope.py" score
            python3 "$TOOLS/collector_transfer.py" plan
            for phase in references probe confirm;do
                python3 "$TOOLS/collector_transfer.py" "$phase" --runtime new-app -j 2
            done
        else
            echo "Native screen did not qualify the paired store for follow-up."
        fi ;;
    armplus)
        python3 "$TOOLS/source_probe.py" broadbase pool collect --source "$source_tree" --work "$WORK/lookup/x86" -j "$jobs"
        python3 "$TOOLS/probe_fit.py" train
        arm_tools
        python3 "$TOOLS/transfer.py" configure --armplus
        make -C "$source_tree" O="$WORK/armplus-options" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- allmodconfig
        cp "$WORK/armplus-options/.config" "$LAB/config/armplus-choices.config"
        python3 "$TOOLS/arm_extend.py" "$source_tree" "$WORK/armplus-config" --choices "$LAB/config/armplus-choices.config"
        cmp "$WORK/armplus-config/.config" "$LAB/config/armplus.config"
        cmp "$WORK/armplus-config/armplus.json" "$LAB/config/armplus.json"
        if test -f "$LAB/models/reportpair/screen.json";then
            python3 "$TOOLS/rank_state.py" --source "$source_tree"
            python3 "$TOOLS/first_lines.py" --source "$source_tree"
        fi
        for k in armplus armplusstack;do
            python3 "$TOOLS/build.py" "$source_tree" "$WORK/armplus-objects" "$k" images -j "$jobs"
            python3 "$TOOLS/arm_inputs.py" "$k" "$WORK/armplus-objects"
            if test "$k" = armplus && test -f "$LAB/models/first-lines/protocol.json";then
                python3 "$TOOLS/first_lines.py" --source "$source_tree" --images images --next "$k"
            fi
            trial "$k" armguest "$k/kunit" kunit
            if test "$k" = armplus;then
                python3 "$TOOLS/transfer.py" baselines armguest --armplus
            else
                python3 "$TOOLS/transfer.py" measure armguest --armplus
            fi
            profile "$k" armguest
            audit "$k" armaudit
            python3 "$TOOLS/learn.py" "$k"
            if test "$k" = armplus;then
                python3 "$TOOLS/source_probe.py" armplus pool collect --source "$source_tree" --work "$WORK/lookup/arm64" -j "$jobs"
                python3 "$TOOLS/probe_fit.py" evaluate
                if test -f "$LAB/models/first-lines/protocol.json";then
                    python3 "$TOOLS/rank_state.py" --source "$source_tree"
                    python3 "$TOOLS/first_lines.py" --source "$source_tree"
                    python3 "$TOOLS/entry_confidence.py" plan
                fi
            fi
        done ;;
    riscv)
        python3 "$TOOLS/packages.py" "$LAB/config/debian-rv-compiler.json" rv-cross
        python3 "$TOOLS/packages.py" "$LAB/config/debian-riscv64.json" rv-users
        export RV_TOOLS="$WORK/rv-cross/local/usr"
        export PATH="$RV_TOOLS/bin:$PATH" LD_LIBRARY_PATH="$RV_TOOLS/lib/x86_64-linux-gnu:$LD_LIBRARY_PATH"
        python3 "$TOOLS/transfer.py" configure --riscv
        bash "$TOOLS/configure-riscv.sh" "$source_tree" "$WORK/rvconfig"
        cmp "$WORK/rvconfig/.config" "$LAB/config/riscv64.config"
        guest rvguest rv-runtime.json --riscv64-root "$WORK/rv-users/local" --sysroot "$WORK/rv-cross/local"
        cp rvguest/manifest.json "$LAB/config/rv-manifest.json"
        guest rvaudit rv-audit-runtime.json --riscv64-root "$WORK/rv-users/local" --sysroot "$WORK/rv-cross/local" --audit
        for k in rvbase rvstack;do
            python3 "$TOOLS/build.py" "$source_tree" "$WORK/rvobjects" "$k" images -j "$jobs"
            python3 "$TOOLS/rv_inputs.py" "$k" "$WORK/rvobjects"
            if test "$k" = rvbase && test -f "$LAB/models/first-lines/protocol.json";then
                python3 "$TOOLS/rank_state.py" --source "$source_tree"
                python3 "$TOOLS/first_lines.py" --source "$source_tree" --images images --next "$k"
                if test -f "$LAB/models/entry-confidence/plan.json";then
                    python3 "$TOOLS/entry_confidence.py" freeze
                fi
            fi
            python3 "$TOOLS/rv_boot.py" "$LAB/builds/$k/Image" rvguest "$LAB/logs/$k/kunit" kunit
            if test "$k" = rvbase;then
                python3 "$TOOLS/transfer.py" baselines rvguest --riscv
            else
                python3 "$TOOLS/transfer.py" measure rvguest --riscv
            fi
            python3 "$TOOLS/rv_boot.py" "$LAB/builds/$k/Image" rvguest "$LAB/logs/$k/profile" profile
            python3 "$TOOLS/fields.py" "$LAB/builds/$k" "$LAB/logs/$k/profile" "$LAB/results/$k"
            python3 "$TOOLS/rv_boot.py" "$LAB/builds/$k/Image" rvaudit "$LAB/logs/validation/$k" audit --cpus 2
            python3 "$TOOLS/learn.py" "$k"
        done ;;
    devices)
        python3 "$TOOLS/packages.py" "$LAB/config/device-packages.json" equipment
        guest devices hardware-runtime.json --coverage --hardware "$WORK/equipment/local"
        cp devices/manifest.json "$LAB/config/hardware-manifest.json"
        targets=(mib digits smaps batch filemap stack guided locality vmlookup)
        if test -f "$LAB/builds/tuned/build.json";then targets+=(tuned);fi
        if test -f "$LAB/builds/adapted/build.json";then targets+=(adapted);fi
        if test -f "$LAB/builds/plainopt/build.json";then targets+=(plainbase plainopt);fi
        if test -f "$LAB/builds/broadstack/build.json";then targets+=(broadbase broadstack);fi
        if test -f "$LAB/builds/broadopt/build.json";then targets+=(broadopt);fi
        python3 "$TOOLS/hardware.py" devices "${targets[@]}" --collect --notes gcov -j 2 ;;
    exposure)
        python3 "$TOOLS/extended.py" --exporter exporter-cov --applications applications-cov --postgres db-cov --collect -j "$jobs"
        python3 "$TOOLS/reach.py" --collect -j "$jobs" ;;
    rebuild)
        python3 "$TOOLS/rebuild_check.py" "$source_tree" objects base mib digits smaps batch filemap stack vmlookup -j "$jobs" ;;
    report)
        python3 "$TOOLS/learn.py" --verify
        python3 "$TOOLS/changes.py"
        python3 "$TOOLS/memory.py"
        python3 "$TOOLS/neighbors.py" --images images
        python3 "$TOOLS/rank_state.py" --source "$source_tree"
        if test -f "$LAB/dependencies/modules/armstack.json.gz";then
            python3 "$TOOLS/module_fit.py" --source "$source_tree"
        fi
        if test -f "$LAB/models/first-lines/protocol.json";then
            python3 "$TOOLS/first_lines.py" --source "$source_tree"
        fi
        python3 "$TOOLS/review_order.py"
        python3 "$TOOLS/line_panel.py" --source "$source_tree" --images images
        python3 "$TOOLS/report.py"
        python3 -c 'from surface import ROOT;from learn import ledger;from deps import checkpoint;checkpoint(ROOT,ledger(ROOT),write=True)'
        python3 "$TOOLS/catalog.py" "$source_tree" "${DEFAULT_BUILD:-stack}" source-cache \
                --compact "$WORK/Kernel-Lens-Compact.html"
        python3 "$LAB/tests/test_lab.py"
        python3 "$LAB/tests/test_extra.py"
        python3 "$LAB/tests/test_learning.py"
        python3 "$LAB/tests/test_modules.py"
        python3 "$LAB/tests/test_wide.py"
        python3 "$LAB/tests/test_wide_summary.py"
        python3 "$LAB/tests/test_workload_weights.py"
        python3 "$LAB/tests/test_zram.py"
        python3 "$LAB/tests/test_native.py"
        python3 "$LAB/tests/test_host_mix.py"
        python3 "$LAB/tests/test_counters.py"
        python3 "$LAB/tests/test_formatter_transfer.py"
        python3 "$LAB/tests/test_entry_scope.py"
        python3 "$LAB/tests/test_line_model.py"
        python3 "$LAB/tests/test_next_lines.py"
        python3 "$LAB/tests/test_path_update.py"
        python3 "$LAB/tests/test_mix.py"
        python3 "$LAB/tests/test_ledger_identity.py"
        python3 "$LAB/tests/test_collector_transfer.py"
        python3 "$LAB/tests/test_zdrive.py"
        python3 "$LAB/tests/test_joint.py"
        python3 "$LAB/tests/test_source_probe.py"
        python3 "$LAB/tests/test_armplus.py"
        python3 "$LAB/tests/test_one_test.py"
        python3 "$LAB/tests/test_guard.py"
        python3 "$LAB/tests/test_riscv.py"
        python3 "$LAB/tests/test_web_masks.py"
        python3 "$LAB/tests/test_common.py"
        node "$LAB/tests/shared.js"
        python3 "$LAB/tests/test_linked_inputs.py"
        python3 "$LAB/tests/test_graph_pack.py"
        python3 "$LAB/tests/test_schema.py"
        python3 "$LAB/tests/test_components.py"
        python3 "$LAB/tests/test_storage.py"
        python3 "$LAB/tests/test_localizer.py"
        python3 "$LAB/tests/test_rank_state.py"
        python3 "$LAB/tests/test_first_model.py"
        python3 "$LAB/tests/test_registration_cost.py"
        python3 "$LAB/tests/test_review.py"
        python3 "$LAB/tests/test_postgres.py"
        python3 "$LAB/tests/test_comparisons.py"
        node "$LAB/tests/entry_lines.js" "$WORK/Kernel-Lens-Compact.html" ;;
    *) echo "Use one phase at a time in this order"
       echo "inputs base screen stack exporter applications coverage guided locality arm64 vmlookup tuned refresh postgres noentry wide wide-opt zram joint counters counter-kernels armplus riscv devices exposure rebuild report fieldmix preview-edit experiment finish-edit"
       exit 2 ;;
esac
