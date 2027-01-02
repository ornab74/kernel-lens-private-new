# Reproduce Proof

## Small checkout

These commands retrieve the new experiments and six earlier input files.
They omit the old kernel builds and the model storage branch. They also
work as a guide to which files to keep when copying the project.

```sh
GIT_LFS_SKIP_SMUDGE=1 git clone --depth=1 --filter=blob:none \
  --single-branch --branch main --no-tags --no-checkout \
  https://github.com/ornab74/kernel-lens-private-new.git proof-source
cd proof-source
git sparse-checkout set --no-cone \
  '/LICENSE' '/binary-first/natural/' \
  '/binary-first/apps/inputs/png.gz' \
  '/binary-first/apps/inputs/requests.tsv.gz' \
  '/binary-first/apps/inputs/sort.gz' \
  '/binary-first/apps/inputs/symbols.tsv.gz' \
  '/binary-first/apps/table/symbols.tsv.gz' \
  '/binary-first/apps/wide/inputs/find.gz'
git checkout main
cd binary-first/natural
python3 -B verify.py examples
```

For a ZIP extraction, start at `proof-natural/binary-first/natural`.
Use a Linux ZIP tool that preserves execute permissions, such as
`unzip`. The examples check does not execute an ELF. The replay
checks below require Linux execution. If a file was saved through a
browser, verify the digest using an independently trusted copy of the
repository before enabling execution.

## Verification levels

At an in-progress checkpoint use `verify.py examples`. The other modes
require the final `RELEASE.sha256`, complete observation records, timing
data and rendered viewer for that release.

| Command | What it checks |
|---|---|
| `python3 -B verify.py examples` | Predict the assistant images again from the decoded plans. Reconstruct both C forms for 32 applications and compare them with the saved files. |
| `python3 -B verify.py` | Also check the release list, every other distributed image, both C files, portable plans, guest transcripts, replication outcome vectors and offline viewer. |
| `python3 -B verify.py replay` | Additionally rebuild support libraries and fitted models, replay model outputs and visible selection, run native checks, build and test both forms of C with GCC and TinyCC, recalculate statistical summaries from saved samples and check the JS implementations against short cases. |
| `python3 -B verify.py extended` | Also regenerate and execute the [fresh replication inputs](replication). This launches more than half a million processes. |
| `python3 -B verify.py --browser` | Add a Chromium check of the offline application, including file downloads, turns, custom input and a deliberately altered checksum. Can be combined with any check or replay. |

A clean Git checkout plus `python3 -B verify.py` is the fastest independent
integrity check. It uses Python's standard library. It executes the
project's verification scripts, never a downloaded model or application.
This step can read archived observations but cannot demonstrate what the
host measured in the past. Re-running an experiment is a different check.
For single-image inspection use [roundtrip.py](ROUNDTRIP.md).

## Environment for native replays

Use an unprivileged account on Linux x86-64 with seccomp and a writable
temporary directory that permits executing new files. For timing runs
that directory must be on tmpfs. Do not change your host's mount policy
for this experiment. For example, if `/dev/shm` is executable on your
system, use `export TMPDIR=/dev/shm`. Use a compatible disposable Linux
VM when your normal mount options prohibit this.

The reference system ran Linux 6.18.64 and Python 3.12.14. Byte-level
rebuilds of shared assets depend on the original build tools.

| Component | Reference version or requirement |
|---|---|
| Instruction and interval fitting | NumPy 2.3.5, GNU assembler 2.44 |
| Support library, static portable writers | GCC 14.2.0, Debian 14.2.0-19, GNU linker and binutils 2.44, glibc development and static libraries |
| Independent C compiler | TinyCC 0.9.27 for x86-64, `tcc` on PATH. Set `TCC_HOME` only for a relocated installation. |
| Browser algorithm audit | Node.js 24.22.3 |
| Optional browser tests | Python Playwright 1.62.0 and Chromium 156.0.8078.79 |
| Optional guest boots | QEMU system x86 with TCG, qboot firmware, OpenSSL development files and static archives |

`verify.py` uses one thread for linear algebra. It checks the recorded
tool identities when required. A different compiler or numerical stack
can produce different library or fitted-model bytes. Preserve the original
files and report any differences. No LLM download, inference service,
network connection, root access, kernel module or KVM is needed to replay
saved answers.

## Repeat inference as a new observation

Follow [model setup](README.md#ask-the-model) or [restore both
models](backup). Use the 9B weights and the exact server configuration in
[model.py](model.py) for the reported prompt panels. Four requests can
share the CPU at once. This can take hours. The 4B weights belong to the
earlier [development study](development) and [a matched first-answer
comparison](paired). To avoid changing published
evidence, collect into entirely new folders. The following commands check
that each observation belongs to its prompt, reconstruct the visible
feedback and verify the stopping rule.

```sh
set -e
d=$(mktemp -d)
sock="$HOME/.cache/proof-model/proof.sock"
for panel in study extra live
do
    python3 -B -m "$panel.collect" run --socket "$sock" --directory "$d/$panel"
    python3 -B -m "$panel.collect" verify --directory "$d/$panel"
done
```

To resume an interrupted panel rerun its `run` command with the same
directory. A completed collection is immutable. Fresh sampling can change
answers and costs even with the same seeds. It never updates the published
leaderboard. The scripted score replays refer to the saved observations
bundled with the project. Use the [batch CLI](repair) and [session CLI](live)
to test separate responses against independent inputs.

## Repeat host timings

Use an idle compatible host. Finish inference and guest work first.
The timing harnesses pin the measuring process and its children to one
available CPU. They require executable tmpfs. Run each experiment alone
and write the new measurements to new paths. These commands do not
modify the published samples.

```sh
set -e
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
d=$(mktemp -d)
python3 -B -m study.bench collect --raw "$d/main.gz"
python3 -B -m study.aggregate --raw "$d/main.gz" --summary "$d/main.json" --create
for runner in extra.measure portable.latency repair.measure live.measure cached.bench dialect.measure syntax.measure
do
    python3 -B -m "$runner" collect --raw "$d/$runner.gz"
    python3 -B -m "$runner" summary --raw "$d/$runner.gz" --summary "$d/$runner.json" --create
done
```

The C build measurements in the [original plan](study/TIMING.md) use
two compilers on the **labelled** standalone translation unit. Both C
forms are tested for correctness. The separate [cached-library
experiment](cached/PLAN.md) times all four combinations and separates
support preparation from per-application work. Do not add nested timers,
count warmups in the sample size, treat concurrent language requests as
serial wall time or extrapolate to a whole Linux system.

## Repeat the Linux guest work

The archive contains the shell-free supervisors, catalogs, plans,
observations and compressed console logs. It omits kernel images.
[Prepare six pinned kernels](../apps/REPRODUCE.md#rerun-the-guest-experiments)
from the full repository and the separate kernel artifacts. Follow the
[batch boot instructions](portable/README.md) and the [interactive and
repair instructions](portable/EXTENDED.md). No guest elapsed time enters
the speed comparisons. The current host kernel is never modified.
