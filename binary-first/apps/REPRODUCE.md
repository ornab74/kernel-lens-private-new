# Reproduce Proof apps

[How to use the programs](README.md) · [Results](RESULTS.md) · [File inventory](RELEASE.sha256)

Use a trusted checkout on Linux x86-64. The experiments execute real
machine code. No root privileges, listening TCP ports, hosted inference
service or GPU are needed. The Linux host must permit additional
seccomp filters, Unix datagram socket filters and executable temporary
files. Run everything from `binary-first/apps` unless stated otherwise.

## Small checkout

The following keeps the history of main without downloading the
large kernel builds. Run from a new directory.

```sh
git clone --single-branch --branch main --no-tags --no-checkout \
  --filter=blob:none https://github.com/ornab74/kernel-lens-private-new.git proof-linux
cd proof-linux
git sparse-checkout set --no-cone '/LICENSE' '/binary-first/apps/' \
  '/kernel-system/tools/counter.c' '/kernel-system/vendor/qemu-plugin.h'
git checkout main
cd binary-first/apps
git rev-parse HEAD
sha256sum --quiet -c RELEASE.sha256
sh demo.sh
```

If you extracted the ZIP, enter its `binary-first/apps` directory instead.
Some extractors discard executable permissions. In that case, after
checking the hashes, restore the writer modes with

```sh
chmod 700 proof-apps proof-pipe compact/proof-apps \
  many/proof-dense many/proof-many wide/proof-apps wide/proof-pipe \
  table/proof-table bulk/proof-batch
```

The shell demo uses only the native writers, a POSIX shell, `cmp` and
core utilities. It verifies five worker files, their actual outputs
and the first policy. The [examples](README.md#three-ways-to-try-it)
show the current versions and the kernel test. With Python 3.12 the quick
integration tests use only the standard library.

```sh
python3 -B -m unittest test_apps test_revised test_table
```

## Replay the evidence

Install NumPy in your test environment. The reported setup used
CPython 3.12.14 and NumPy 2.3.5. The first command checks the saved
files, retrains the predictors, tests the examples, authenticates the
linked inputs against recorded digests, recalculates the measurements
from the raw records and regenerates the offline HTML in memory. It runs
native programs. It does not start QEMU or collect new timings.

```sh
python3 -B replay.py
python3 -B replay.py --history
```

The second invocation adds a first-parent Git audit. It needs the main
branch history and the complete tracked file set under this directory.
Omit `--history` in the ZIP or a shallow clone. The audit checks that
the prediction and experiment records were added in the stated order
and that registered files were not silently replaced. No digest made
by the project itself proves who authored it.

**Optional browser check.** Install Python Playwright and Chromium.
Use a system `chromium` executable or Playwright's Chromium installation.
The test runs offline in a browser context with Web Crypto, intercepting
one in-memory document load. It compares 8,873 binary and C hash pairs,
checks downloads, reimports samples, rejects damaged inputs and tests
390 chart and viewport states.

```sh
python3 -B studio.py --browser
```

**Full native and C verification.** Add Pillow (tested with 13.0.0),
GCC 14.2.0, TinyCC 0.9.27, libc development files, Linux headers,
GNU grep, GNU sort, awk and gzip. The Debian package names for the
compilers are `gcc` and `tcc`. The programs expect x86-64 Linux system
headers, readable `/proc/self/status` and `/dev/full`. Set `TMPDIR`
to an executable directory if the default location disables execution.

```sh
python3 -B replay.py --history --full --workers 3 --browser
git status --short
```

This repeats the original and revised input checks, exact capacity
tests, the two socket policy families and the 103 timing fixtures.
It includes 4,096 table jobs on each of the first two releases and
4,608 on the third, rebuilding each recovered query with both
compilers. The first 4,096 jobs overlap across releases. It also
exercises both initial batch paths, the confined six-mode batch
writer and the ten additional `awk` reports. To rerun just the final
batch validation use `python3 -B -m bulk.validate` with NumPy.
Use fewer workers for a small machine. Omit
`--browser` to run without Chromium. The compilers check **recovered C**
after direct prediction. They also build the optional measurement
supervisors below.

Use `replay.py --full` to run the original validator. Its frozen
`validate.py` collects a hash for every `source/*.inc` in its directory.
The table processor added `source/pipe.inc` afterward. To preserve
the original record, the replay creates a temporary copy with exactly
the original seven templates and runs the unmodified validator there.
It checks the eighth template in the separate table study. Running
the historical script directly in today's tree includes the extra
template and fails the record comparison.

## Collect new application timings

Use a quiet host and run the collectors one at a time. The timings
require an executable **tmpfs** with space for program files, inputs
and outputs. Point `TMPDIR` to such a directory. Many installations
mount `/dev/shm` with `noexec`. Check local policy before choosing the
path. The published experiment ran with a single CPU selected from
the process affinity set. Each collector accepts `--cpu N` to choose
a specific allowed processor. Preserve the saved evidence by always
using fresh paths.

```sh
set -eu
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
out=$(mktemp -d)
printf 'Saving the run under %s\n' "$out"
python3 -B benchmark.py collect --target "$out/host.json.gz"
python3 -B benchmark_results.py --path "$out/host.json.gz" \
  --output "$out/application-results.json" --create
python3 -B many_bench.py collect --path "$out/batches.json.gz"
python3 -B many_bench.py report --path "$out/batches.json.gz" \
  --output "$out/batch-results.json"
python3 -B -m table.bench collect --path "$out/table.json.gz"
python3 -B -m table.results --path "$out/table.json.gz" \
  --output "$out/table-results.json" --create
```

Compare local values with [the first study](timing/results.json) and
[the initial batch study](many/results.json), and [the table study](table/results.json).
The other studies below combine native host data and guest observations
or check functionality in a guest.

## Rebuild the input data

This optional step requires files outside the small checkout.
For a smaller VM-only checkout skip to the next section.
A full worktree of main works. To expand the small checkout
in place, run `git sparse-checkout disable` at its repository root
with several GiB free. Keep the same commit. Return to
`binary-first/apps` and run

```sh
python3 -B datasets.py
python3 -B chain_cases.py
python3 -B wide_data.py
python3 -B -m table.data
```

This verifies the datasets against the archived Linux console logs,
kernel symbol indexes, screenshots and saved server records. To also
regenerate both sets of HTTP transactions, add `--collect` to
`datasets.py` and `wide_data.py` with `LENS_NGINX` pointing at Nginx.
These tests start a temporary local server on a private Unix socket.
Check the Nginx executable hash in [the input manifest](inputs/manifest.json)
and [the additional sources](wide/inputs/sources.json). A different
server build can change the resulting receipts.

## Rerun the guest experiments

If you started with the small Git checkout above, add these files
to restore the six images. The base image is about 14 MiB. A full
checkout already has them. The ZIP supports replay of the saved
measurements. Use a Git checkout for fresh VM runs.

```sh
(cd ../.. && git sparse-checkout add \
  '/restore.py' '/hyperscale/*.py' '/hyperscale/*/*.py' \
  '/hyperscale/*/evidence/deltas-*.json' '/kernel-system/tools/*.py' \
  '/kernel-system/guest/cases.tsv' '/kernel-system/builds/base/bzImage')
```

Use a fresh directory and keep one copy of the reference images for
all five panels. Install `bsdiff4==1.2.6` and GNU gzip to restore the
six original images. The commands read only the needed files from the
pinned data commit, in a separate partial Git database. The restoration
checks the hashes of the base, deltas and reconstructed files.

```sh
set -eu
d=$(mktemp -d)
printf 'Saving images and observations under %s\n' "$d"
git init -q --bare "$d/kernels.git"
git --git-dir="$d/kernels.git" remote add origin \
  https://github.com/ornab74/kernel-lens-private-new.git
git --git-dir="$d/kernels.git" config remote.origin.promisor true
git --git-dir="$d/kernels.git" config remote.origin.partialclonefilter blob:none
git --git-dir="$d/kernels.git" fetch --quiet --no-tags --depth=1 \
  --filter=blob:none origin bb8119c5c6c6ae8a9cc7a88e7822daee6174b2f4
python3 -B guest_images.py "$d/images" --artifacts "$d/kernels.git"
```

Use QEMU with TCG plugins (tested on `qemu-system-x86_64` 10.0.13),
`qboot.rom`, GLib development headers, GNU binutils and static libc
development files. For the last two studies also install the OpenSSL
development headers and static libcrypto (Debian `libssl-dev`).
The repository supplies the matching plugin header
and [counter source](../../kernel-system/tools/counter.c). The default
firmware directory is `/usr/share/qemu`. Override it with `QEMU_DATA`
if needed. `GLIB_ROOT` defaults to `/` and is the prefix above
`usr/include/glib-2.0`. Each virtual machine has one emulated processor,
768 MiB of RAM, no external disk and no network device. Use one worker
instead of three if resources are tight.

Keep the same shell and the executable tmpfs setting for the native
timings. Use this sequence to keep the VM jobs and host timings apart.

```sh
set -eu
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python3 -B kernel_run.py guests --images "$d/images" --target "$d/first" --workers 3
python3 -B kernel_run.py host --target "$d/first"
python3 -B kernel_results.py --folder "$d/first" \
  --output "$d/first-results.json" --create

python3 -B packed_bench.py guests --images "$d/images" --folder "$d/short" --workers 3
python3 -B packed_bench.py host --folder "$d/short"
python3 -B packed_results.py --folder "$d/short" \
  --output "$d/short-results.json" --create

python3 -B wide_bench.py guests --images "$d/images" --folder "$d/second" --workers 3
python3 -B wide_bench.py host --folder "$d/second"
python3 -B wide_results.py --folder "$d/second" \
  --output "$d/second-results.json" --create

python3 -B -m boot.run guests --images "$d/images" --folder "$d/end" --workers 2
python3 -B -m boot.run report --folder "$d/end" --output "$d/end.json"

python3 -B -m bulk.bench guests --images "$d/images" --folder "$d/bulk" --workers 2
python3 -B -m bulk.bench host --folder "$d/bulk"
python3 -B -m bulk.results --folder "$d/bulk" --output "$d/bulk.json" --create
```

Read the plans before interpreting differences across machines.
The [first](kernel/PLAN.md), [compact](compact/METHODS.md),
[revised application](wide/TIMING.md), [functional boot](boot/PLAN.md)
and [checked export](bulk/PLAN.md) experiments specify which
comparisons are paired, which costs are included and which outcomes
count as improvements. A new machine can produce different elapsed
times and counts. Validation of outputs, identities, order and controls
must still pass.
