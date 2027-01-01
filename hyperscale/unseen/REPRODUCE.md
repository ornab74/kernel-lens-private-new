# Rebuilding and replaying the experiments

Start at the root of a full Git clone. Use Python 3.12, GNU binutils and
GNU gzip. The later fits and the independent numerical checks use NumPy.
The optional image reconstruction step uses bsdiff4.

```sh
set -eu
python3 -m venv /tmp/lens-venv
. /tmp/lens-venv/bin/activate
python3 -m pip install numpy==2.3.5 bsdiff4==1.2.6
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
python3 -m unittest discover -s hyperscale -p 'test_field*.py'
```

## Recheck saved results

For a completed release, this single offline command replays all five
studies, the numerical audits, measurement checks, model packaging and
self-tests, the shortlist and workload explorer, and the fresh monitoring
exercise. The three Linux 6.12 studies share a reader. The Linux 6.14
study uses two prospective readers, one for each stage. The Linux 6.13
reader handles the eight additional workflows.
Replay also verifies build identities, return-to-stock receipts, the five
original guest manifests, the workflow overlay, timing record structure,
post-incident boot results and the file inventory.
It does not recreate timing measurements or boot a guest.

```sh
python3 -B -m hyperscale.release verify
```

The separate `artifacts` branch contains image data and kernel sources.
To repeat the additional check recorded when the release was assembled,
use the exact data commit recorded on `main`. This reads the six source
archives, verifies their [maintainer signatures](../signatures/README.md)
and reapplies the seven registered performance edits to temporary copies
of their source files. It compares each source digest to its recorded build,
reconstructs all 147 boot images and checks their ELF identities and executable
sections. This additional step requires GnuPG, XZ Utils, patch and bsdiff4.
Keep at least two gigabytes of scratch space free. A shallow clone must fetch
the recorded revision if it predates the tip of the branch.

```sh
git fetch origin artifacts:refs/remotes/origin/artifacts
revision=$(python3 -c 'import json; print(json.load(open("hyperscale/release.json"))["artifacts"]["commit"])')
python3 -B -m hyperscale.release verify --artifacts "$revision"
```

To enforce all lab eligibility targets after replay, run `python3 -B -m
hyperscale.release gate`. Exit 2 after a successful replay means at least
one target failed. Other failures require investigation. The command
never approves a deployment.

With complete Git history, run `python3 -B -m hyperscale.timeline --verify`
to check the order of the publication commits and that each evidence
file entered the first-parent history exactly once. This check is
separate from the offline data replay so an exported archive remains
usable. The [timeline code](../timeline.py) compares Git graph positions.
It can show that forecasts were published before the corresponding raw
records. It cannot determine when an uncommitted guest was first run.

The commands below read raw evidence on `main`. They require neither a
virtual machine nor Linux source archives. Run them after the matching
evidence checkpoint has been published.

```sh
python3 -m hyperscale.unseen.protocol verify
python3 -m hyperscale.unseen.audit
python3 -m hyperscale.unseen.study verify
python3 -m hyperscale.unseen.audit --scores
python3 -m hyperscale.unseen.uncertainty verify
python3 -m hyperscale.transport.study verify
python3 -m hyperscale.transport.audit --scores
python3 -m hyperscale.forward.study verify
python3 -m hyperscale.forward.audit --scores
python3 -m hyperscale.crossseries.study verify
python3 -m hyperscale.crossseries.audit --scores
python3 -m hyperscale.crossseries.portable cold --verify
python3 -m hyperscale.crossseries.portable updated --verify
python3 -m hyperscale.workloads.study verify
python3 -m hyperscale.workloads.portable --verify
python3 -m hyperscale.repeatability.study verify
python3 -m hyperscale.measurement.replay --verify
python3 -m hyperscale.measurement.markers verify
python3 -m hyperscale.decisions.study verify
python3 -m hyperscale.decisions.view --verify
python3 -m hyperscale.decisions.figures --verify
python3 -m hyperscale.shadow.drill verify
```

`verify` checks reproducibility. To enforce the performance criteria,
substitute `gate` for `verify` in each experiment's `study` command. A verified
study that misses a target returns 2. Treat missing or damaged inputs
as errors. No exit code authorizes a kernel installation.

Each measurement preserves the assignment, serial output, raw CSV and
metadata in one gzip JSON record with base64 file bodies. Inspect the
first measurement in memory with this example.

```sh
python3 - <<'PY'
from hyperscale.unseen.design import DATA, schedule
from hyperscale.unseen.records import path_for, unpack
row = schedule('6.12.123', 'standard')[0]
files = unpack(path_for(DATA, row).read_bytes(), row)
print(row)
print(files['serial.txt'].decode())
print(files['counters.csv'].decode())
PY
```

## Restore exact images and source

The GitHub ZIP of `main` omits the separate data branch. Use a trusted
revision. [restore.py](../../restore.py) checks paths, the SHA-256 of
every part and the full file. Existing files must match. Work in a
large, disposable directory outside the checkout.

```sh
git fetch origin artifacts:refs/remotes/origin/artifacts
python3 restore.py --list
python3 restore.py --group source
python3 restore.py --group field-source
work=$(mktemp -d)
for v in 6.12.123 6.12.122; do
    python3 restore.py --group "field-$v"
    python3 -m hyperscale.unseen.images restore "downloads/linux-field/$v" \
        --release "$v" --images "$work/images-$v"
done
python3 restore.py --group field-6.12.100
python3 -m hyperscale.transport.build restore --folder downloads/linux-field/6.12.100 \
    --images "$work/images-6.12.100"
python3 restore.py --group field-6.12.124
python3 -m hyperscale.forward.build restore --folder downloads/linux-field/6.12.124 \
    --images "$work/images-6.12.124"
python3 restore.py --group field-6.14.11
python3 -m hyperscale.crossseries.build restore --folder downloads/linux-field/6.14.11 \
    --images "$work/images-6.14.11"
python3 restore.py --group field-6.13.12
python3 -m hyperscale.workloads.build restore --folder downloads/linux-field/6.13.12 \
    --images "$work/images-6.13.12"
```

Each delta encodes differences after expanding both internal gzip
payloads. The first two series use the historical base on `main`.
For 6.12.100, 6.12.124, 6.14.11 and 6.13.12 the reader reconstructs the release's
clean reference from that historical base, then uses the clean image
as the parent of each candidate. This avoids storing the same release
differences in every candidate. A request for a single candidate still
requires that release's reference delta. The reader verifies the base,
delta size and digest, expanded length and hash of the recompressed
image. It checks the boot header, ELF build ID and text section when
restoring. Use `verify` in place of `restore` to check reconstructions
without writing them. A hash confirms identity relative to a trusted
record. It cannot authenticate the original producer.

## Prepare an independent measurement machine

Use an x86-64 Debian 13 machine with several CPU cores, 16 GiB RAM and
tens of GiB of disposable space. Limit parallelism to fit the available
memory. We used GCC 14.2.0-19, GNU ld 2.44 and QEMU 10.0.13. Compiler,
headers, Python system modules and libraries affect guest image bytes.
The collection code checks exact hashes before execution. Keep runs
with different inputs as a separately named experiment.

`runtime fetch` uses the recorded Debian package lists, verifies the
packages and unpacks them without installing anything on the host.
Debian can rotate packages out of its mirror. Keep a verified package
cache. Continue in the shell with `work` set above.

```sh
p="$work/packages"
python3 -m hyperscale.unseen.runtime fetch "$p"
host="$p/host/local/usr"
export PATH="$host/bin:$PATH" QEMU_DATA="$host/share/qemu"
export LD_LIBRARY_PATH="$host/lib/x86_64-linux-gnu"
export LIBRARY_PATH="$LD_LIBRARY_PATH" C_INCLUDE_PATH="$host/include"
export M4="$host/bin/m4" BISON_PKGDATADIR="$host/share/bison"
```

### Build fresh images

Compile the first reference separately to supply fixture headers.
Build the five guest roles from the fixed Linux 6.12.123 corpus. This
keeps the inputs and the external module compilation task constant even
when the booted kernel has a different release. Those fixture modules
are never loaded. Each kernel build runs `make bzImage modules` and
compares the boot image’s executable section with the just-linked ELF.

The application fixture includes Kbuild’s generated command records
and its host executable `objtool`. These retain absolute paths. The
runtime builder makes a disposable copy of the headers, substitutes
the recorded source and object roots in generated `.cmd` files, and
rebuilds the tool with GCC’s `-ffile-prefix-map` when necessary. It
requires the exact historical hashes of each changed record, the
executable and the final guest image. The kernel object tree is untouched.

```sh
run="$work/repetition"
b="$work/build-6.12.123"
python3 -m hyperscale.unseen.build "$b" kernel-lab/linux-6.12.123.tar.xz \
    --jobs 4 --prepare-only
for role in standard audit applications exporter postgres; do
    python3 -m hyperscale.unseen.runtime build "$work/$role" --role "$role" \
        --source "$b/linux-6.12.123" --objects "$b/objects" --packages "$p"
done
python3 -m hyperscale.unseen.build "$b" --dest "$run" --jobs 4
python3 -m hyperscale.unseen.build "$work/build-6.12.122" \
    downloads/linux-field/linux-6.12.122.tar.xz --release 6.12.122 --dest "$run" --jobs 4
python3 -m hyperscale.transport.build compile --source downloads/linux-field/linux-6.12.100.tar.xz \
    --work "$work/build-6.12.100" --dest "$work/second" --jobs 4
python3 -m hyperscale.forward.build compile --source downloads/linux-field/linux-6.12.124.tar.xz \
    --work "$work/build-6.12.124" --dest "$work/third" --jobs 4
python3 -m hyperscale.crossseries.build compile --source downloads/linux-field/linux-6.14.11.tar.xz \
    --work "$work/build-6.14.11" --dest "$work/series" --jobs 4
python3 -m hyperscale.workloads.build compile --source downloads/linux-field/linux-6.13.12.tar.xz \
    --work "$work/build-6.13.12" --dest "$work/workflows" --jobs 4
```

Absolute paths can affect compiler debug data, the ELF build ID and
the final compressed image. The original builds used the same path
`/dev/shm/lens-study` on two disposable filesystems for the first two
releases, `/dev/shm/challenge` for 6.12.100, `/dev/shm/forward` for
6.12.124, `/dev/shm/series` for 6.14.11 and `/dev/shm/workloads` for
6.13.12. A different image needs
its own manifest. To test archived images instead, use fresh result
directories and copy in only the corresponding `evidence/builds` folder.
Set `--images` to the restored directory in the commands that follow.

### Check the return to an unmodified build

The builder reuses an object tree within each release. Immediately after
the last variant, the edited source files are back at their original
contents, but the most recent build still reflects the last variant.
Run this optional check once per completed series, before disposing
of its tree. It builds the unmodified version again and compares the
resulting boot image, linked ELF and every module with the initial
reference. It also checks the metadata and the source hashes.

```sh
for v in 6.12.123 6.12.122; do
    python3 -m hyperscale.unseen.rebuild "$work/build-$v" --release "$v" --dest "$run"
done
python3 -m hyperscale.unseen.rebuild "$work/build-6.12.100" \
    --release 6.12.100 --dest "$work/second"
python3 -m hyperscale.unseen.rebuild "$work/build-6.12.124" \
    --release 6.12.124 --dest "$work/third"
python3 -m hyperscale.unseen.rebuild "$work/build-6.14.11" \
    --release 6.14.11 --dest "$work/series"
python3 -m hyperscale.unseen.rebuild "$work/build-6.13.12" \
    --release 6.13.12 --dest "$work/workflows"
```

The `return-to-stock-*.json` records make an incremental build error at
the end of a series observable. A matching reference cannot rule out
every transient error in an intermediate build.

### Repeat the first study

Run the calibration before collecting any candidates. The two freezes
are separate. Publish or independently timestamp both locks before the
first evaluation guest. Code cannot prove the chronology of a private run.

```sh
for v in 6.12.123 6.12.122; do
    python3 -m hyperscale.unseen.protocol seal --release "$v" --dest "$run"
done
python3 -m hyperscale.unseen.collect "$work/standard" --train --dest "$run" --workers 4
python3 -m hyperscale.unseen.protocol freeze --dest "$run"
python3 -m hyperscale.unseen.uncertainty freeze --dest "$run"
python3 -m hyperscale.unseen.audit --dest "$run"
```

A fresh run can yield different observations. Each valid slot is
immutable. Repeating a collection command verifies completed records
and resumes only absent slots.

```sh
for v in 6.12.123 6.12.122; do
    images="$work/build-$v/images"
    for panel in standard applications exporter postgres; do
        python3 -m hyperscale.unseen.collect "$work/$panel" --panel "$panel" \
            --images "$images" --release "$v" --dest "$run" --workers 4
    done
    python3 -m hyperscale.unseen.quality "$work/audit" --images "$images" \
        --release "$v" --dest "$run" --workers 2
done
python3 -m hyperscale.unseen.study score --dest "$run"
python3 -m hyperscale.unseen.audit --dest "$run" --scores
python3 -m hyperscale.unseen.uncertainty score --dest "$run"
```

### Repeat the separate transport experiment

The update requires a complete first study. Its four setup profiles and
twelve setup measurements use the clean 6.12.100 image. The stock KUnit
run establishes the release-specific inventory and is counted once.

```sh
second="$work/second"
images="$work/build-6.12.100/images"
python3 -m hyperscale.transport.build seal --dest "$second"
python3 -m hyperscale.transport.reference "$work/standard" --kunit \
    --images "$images" --dest "$second"
for panel in applications exporter postgres; do
    python3 -m hyperscale.transport.reference "$work/$panel" --panel "$panel" \
        --images "$images" --dest "$second"
done
python3 -m hyperscale.transport.study freeze --original "$run" --dest "$second"
python3 -m hyperscale.transport.audit --original "$run" --dest "$second"
```

Publish the second lock independently before running the remaining commands.

```sh
for panel in standard applications exporter postgres; do
    python3 -m hyperscale.transport.study collect --runtime "$work/$panel" \
        --panel "$panel" --images "$images" --original "$run" --dest "$second"
done
python3 -m hyperscale.transport.study quality --runtime "$work/audit" \
    --images "$images" --original "$run" --dest "$second" --workers 2
python3 -m hyperscale.transport.study score --original "$run" --dest "$second"
python3 -m hyperscale.transport.audit --scores --original "$run" --dest "$second"
```

### Repeat the separate forward experiment

Use all 492 verified comparisons from the two previous studies. Keep the
6.12.124 setup guests separate and publish the forward lock before any
6.12.124 candidate guest is booted.

```sh
third="$work/third"
images="$work/build-6.12.124/images"
python3 -m hyperscale.forward.build seal --dest "$third"
python3 -m hyperscale.forward.reference "$work/standard" --kunit \
    --images "$images" --dest "$third"
for panel in applications exporter postgres; do
    python3 -m hyperscale.forward.reference "$work/$panel" --panel "$panel" \
        --images "$images" --dest "$third"
done
python3 -m hyperscale.forward.study freeze --first-study "$run" --second-study "$second" --dest "$third"
python3 -m hyperscale.forward.audit --original "$run" --earlier "$second" --dest "$third"
```

After publication, collect all 268 measurement guests and the remaining
quality records. The stock unit-test guest counts once.

```sh
for panel in standard applications exporter postgres; do
    python3 -m hyperscale.forward.study collect --runtime "$work/$panel" --panel "$panel" \
        --images "$images" --first-study "$run" --second-study "$second" --dest "$third" --workers 4
done
python3 -m hyperscale.forward.study quality --runtime "$work/audit" --images "$images" \
    --first-study "$run" --second-study "$second" --dest "$third" --workers 2
python3 -m hyperscale.forward.study score --first-study "$run" --second-study "$second" --dest "$third"
python3 -m hyperscale.forward.audit --scores --original "$run" --earlier "$second" --dest "$third"
```

### Repeat the independent cross-series experiment

The [6.14.11 experiment](../crossseries/PLAN.md) deliberately fixes
the **published** three source studies in the checkout. Local repetitions
of earlier studies do not replace them. Use the fresh build directory
above, or copy only the `hyperscale/crossseries/evidence/builds` directory
into a new `$work/series` and point `images` at the restored kernels.
The stock kernel establishes the two schema digests for the new series.
Each program retains its historical output checks.

```sh
series="$work/series"
images="$work/build-6.14.11/images"
python3 -m hyperscale.crossseries.build seal --dest "$series"
run_series_guests() {
    python3 -m hyperscale.crossseries.study "$1" --dest "$series" \
        --images "$images" --workers "$2" --scratch "$work" \
        --standard "$work/standard" --audit "$work/audit" \
        --applications "$work/applications" --exporter "$work/exporter" \
        --postgres "$work/postgres"
}
run_series_guests setup 4
python3 -m hyperscale.crossseries.study freeze --dest "$series"
python3 -m hyperscale.crossseries.audit --dest "$series"
python3 -m hyperscale.crossseries.portable cold --dest "$series" --images "$images"
```

Publish the setup evidence, cold lock, predictions, reader and receipt
before collecting the single calibration build and its controls.

```sh
run_series_guests anchor 4
python3 -m hyperscale.crossseries.study update --dest "$series"
python3 -m hyperscale.crossseries.audit --update --dest "$series"
python3 -m hyperscale.crossseries.portable updated --dest "$series" --images "$images"
```

Publish the second lock, update, reader, receipt and calibration records
before executing the twelve other targets. The measurements below
compare both forecast stages on identical pairs.

```sh
run_series_guests evaluate 4
run_series_guests quality 2
python3 -m hyperscale.crossseries.study score --dest "$series"
python3 -m hyperscale.crossseries.study verify --dest "$series"
python3 -m hyperscale.crossseries.audit --scores --dest "$series"
```

### Repeat the held-out workload experiment

This experiment uses the four **published** studies as source data.
The [runtime builder](../workloads/runtime.py) authenticates the base
runtime and appends a second initramfs archive. Its three entries select
the eight jobs, dispatch them and supply the application code. Keep the
base runtime available while running the new jobs. The experiment uses
the exact same ext4 image and counter plugin. `--rehearse` is optional
on a new output directory. It verifies outputs on the old unmodified
kernel without using performance counters.

```sh
wf="$work/workflows"
images="$work/build-6.13.12/images"
python3 -m hyperscale.workloads.build seal --dest "$wf"
python3 -m hyperscale.workloads.runtime "$work/standard" "$work/workjobs"
run_workload_guests() {
    python3 -m hyperscale.workloads.study "$1" --dest "$wf" \
        --images "$images" --workers "$2" --scratch "$work" \
        --standard "$work/standard" --jobs "$work/workjobs" --audit "$work/audit"
}
run_workload_guests setup 4
python3 -m hyperscale.workloads.study freeze --dest "$wf"
python3 -m hyperscale.workloads.study check --dest "$wf"
python3 -m hyperscale.workloads.portable --dest "$wf" --images "$images"
```

Archive the full setup, inputs, forecasts, lock, reader, receipt and
source revision before any of the twelve altered kernels runs. Then
measure the 80 guests and 24 remaining correctness checks.

```sh
run_workload_guests evaluate 4
run_workload_guests quality 2
python3 -m hyperscale.workloads.study score --dest "$wf"
python3 -m hyperscale.workloads.study verify --dest "$wf"
python3 -m hyperscale.workloads.portable --dest "$wf" --images "$images" --verify
```

### Compare cumulative and reset counters

The [diagnostic](../measurement/MARKERS.md) uses the restored 6.12.122
reference with the original four measurement suites. Compile the extra
plugin using the GLib headers from the unpacked Debian packages. Launch
it alongside the original plugin in the same guest. The experiment
does not change any historical counter or accepted observation.

```sh
gcc -O2 -Wall -Wextra -Werror -fPIC -shared -fvisibility=hidden \
    -I kernel-system/vendor -I "$host/include/glib-2.0" \
    -I "$host/lib/x86_64-linux-gnu/glib-2.0/include" \
    hyperscale/measurement/markers.c -o "$work/markers.so"
check_markers() {
    python3 -m hyperscale.measurement.markers "$1" --dest "$work/dual" \
        --image "$work/images-6.12.122/reference" --plugin "$work/markers.so" \
        --scratch "$work" --standard "$work/standard" --applications "$work/applications" \
        --exporter "$work/exporter" --postgres "$work/postgres"
}
check_markers freeze
```

After publishing the lock, run the four cycles. Every attempt enters
the report. A failed stream remains failed.

```sh
check_markers collect
python3 -m hyperscale.measurement.markers score --dest "$work/dual"
python3 -m hyperscale.measurement.markers verify --dest "$work/dual"
```

### Repeat the post-incident boot study

Use the restored 6.12.123 images. The study requires the original
`reference` and `digits-bf` by hash. It is independent of the model
forecasting runs. Keep all sixty outcomes, including a failure to boot.
The [plan](../repeatability/PLAN.md) gives the time limit and grouping.

```sh
repeat="$work/two-cpu"
images="$work/images-6.12.123"
python3 -m hyperscale.repeatability.study freeze --images "$images" --dest "$repeat"
```

Publish the lock before the first repetition. Run the pairs sequentially.

```sh
python3 -m hyperscale.repeatability.study collect --images "$images" \
    --audit "$work/audit" --scratch "$work" --dest "$repeat"
python3 -m hyperscale.repeatability.study score --dest "$repeat"
python3 -m hyperscale.repeatability.study verify --dest "$repeat"
```

The measurement guests use QEMU TCG with one virtual CPU, a fixed
virtual clock configuration, no attached network interface, an initial
RAM filesystem and a private disk snapshot. The two-CPU contract test
uses a separate disposable swap disk. Counter results do not measure
native latency, throughput or energy.
