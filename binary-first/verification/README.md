# A clean replay from GitHub

## Linux applications

We cloned the main branch with full commit history and a sparse
worktree. From `binary-first/apps` we verified the file inventory,
ran the native examples and ran
`python3 -B replay.py --history --full --workers 3 --browser`.
Each replay finished with an empty `git status --short`.

| Revision | Evidence |
|---|---|
| [a87e2206](https://github.com/ornab74/kernel-lens-private-new/commit/a87e2206c276485964a83b2a8e9332c84dcee130) | [First two releases and the local kernel policies](apps-replay.txt) |
| [74c12763](https://github.com/ornab74/kernel-lens-private-new/commit/74c12763ca6d6b215e14276a8f4bc6657164224d) | [Third table release, 16 integration tests and 8,873 browser comparisons](table-replay.txt) |

The latter replay includes 4,096 table queries per early release and
4,608 for the third release. Each was rebuilt and run using GCC and
TinyCC, for 25,600 comparisons with compiler output across versions.
The 4,096 earlier queries recur in all three tests. The logs cover
the revisions named here. The [in-guest writer test](../apps/boot/README.md)
and [confined batch study](../apps/bulk/README.md) arrived later.
See [the replay instructions](../apps/REPRODUCE.md) for the current
verification commands. Recalculating measurements from preserved
observations and collecting new observations are separate steps.

## Full replay including the independent batch checker

On 1 January 2027 we repeated the six-option run on a clean GitHub
checkout after adding the [native checker](../check/README.md) and
the seventh timing study. The command passed, and `git status --short`
was empty before and after. The [395-line console log](checker-replay.txt)
comes from [commit 5fab8b8](https://github.com/ornab74/kernel-lens-private-new/commit/5fab8b840ccf4b313f41fe4da9fa557a6b01f525).
Its `binary-first` tree is `4c69fba6ed175811c4141d54005eaeee50943a66`.
The only redaction replaces the temporary directory on the first line
with `<wheel-directory>`. The published log has SHA-256
`27909db97d71b189a9c9a82f1e403cd391946f7837639a158eb3f4f2e4867bed`.

All **69 unit tests in seven groups** passed, including the two GUI
tests. The process experiments and browser checks also passed. The
checker accepted all 256 valid batch sizes and rejected each of the
22,528 individual bit changes to one example archive. The browser's
ordered batch results matched the native writer for 6,143 earlier
requests and two further sets of 8,192 each. Those 22,527 requests
include equivalent functions.

To replay this revision use the procedure below with the checkout
line replaced by the following command.

```sh
git checkout --detach 5fab8b840ccf4b313f41fe4da9fa557a6b01f525
```

## Original run before the checker

We ran all six options together on Linux x86-64. The command exited
successfully and the checkout stayed clean. The [console log](clean-replay.txt)
records checks on the actual files, including unsuccessful attempts
by the neural writer. This replays the measurements and recalculates
the timing statistics. It does not time a new sample.

| Item | Value |
|---|---|
| Git commit | [a16eaaf8bff438ad0b096ccbeb6d018c1d3df807](https://github.com/ornab74/kernel-lens-private-new/commit/a16eaaf8bff438ad0b096ccbeb6d018c1d3df807) |
| Git tree for `binary-first` | `8b61938d4fa7f66e3714c0aeb1b333db289c9843` |
| Python driver and NumPy | 3.12.14 and 2.3.5 |
| Native desktop runtime | CPython 3.13.5, Tk and a virtual X display |
| C reference checks | GCC 14.2.0 |
| Browser | Chromium 156.0.8078.79 with Playwright 1.62.0 |
| ARM64 and RISC-V 64 | QEMU user mode 10.0.13 |

## Repeat it

Use a trusted checkout with Git history. See the [smaller checkout
instructions](../CHECKOUT.md#option-2-also-check-publication-order-and-the-linux-logs)
and [runtime requirements](../README.md#reproduce). The exact run
used a single-branch clone with main's full history. These commands
select its revision and working directories. Save the log outside
the checkout. Set `TMPDIR` to a writable, executable filesystem.
For `--ports` match both [recorded QEMU binaries](../lab/results/portability.json).
The check compares their version strings and SHA-256 values along
with the program outputs. Omit that option on another QEMU build.

```sh
git clone --single-branch --branch main --no-tags --no-checkout \
  https://github.com/ornab74/kernel-lens-private-new.git proof-replay
cd proof-replay
git sparse-checkout set --cone binary-first hyperscale kernel-system/builds/base \
  kernel-system/config kernel-system/guest kernel-system/logs \
  kernel-system/patches kernel-system/results kernel-system/tools
git checkout --detach a16eaaf8bff438ad0b096ccbeb6d018c1d3df807
git rev-parse HEAD:binary-first
cd binary-first
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
nice -n 7 python3 -B replay.py --gui --history --browser --full --ports --logs \
  >../../proof-replay.txt 2>&1 && git status --short
```

## How to read the original results

- The six unit-test groups ran **61 tests**. Omitting `--gui` skips
  two tests that require a display. The process experiments are separate.
- On 15,210 held-out curves, the neural executable produced 6,129
  verified programs and refused 9,081. The exact join produced all
  15,210. The browser matched every neural decision.
- The two emulated architectures ran 30,420 target processes in the
  port study. Each processed all 256 input levels and additional data.
  This checks outputs and executable format. Native performance on
  those processors remains unmeasured.
- Browser and native batch writers agreed on the ordered bytes for
  6,143 earlier and 8,192 additional requests. Some requests have
  equivalent behaviors.
- The line reader recovered 5,148 contract values from 208 archived
  guest logs. This command does not rebuild or reboot the kernels.

The saved log replaces only the random temporary wheel directory on
line one with `<wheel-directory>`. Its SHA-256 after this change is
`348f0dbeb295d4add3195a48d75ba571be0628c00801c0809e4f63c9fa485e87`.
Elapsed times, temporary paths and tool versions can differ on a new
run. Check the exit code, output digests, counts and final success line.
