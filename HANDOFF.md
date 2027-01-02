# Project handoff

## Model backups and natural-language experiments

Start with [the free-form Linux writer](binary-first/natural), which
includes a saved-response example. The [main model inventory](model-archive)
can be checked against Git independently of the [language weights](binary-first/natural/backup).
The large weights use a separate Git LFS branch. Keep ordinary source
checkouts on `main`. Use the pinned upstream downloads for routine use.

## Linux applications and local kernel filters

Open the [new prompt studio](binary-first/apps/Studio.html) offline or
follow the [Linux quick start](binary-first/apps/README.md). From
`binary-first/apps`, run `sh demo.sh` for a compiler-free check. Use
`python3 -B replay.py --history` to retrain the writers, verify publication
order and regenerate the measurements from the raw records. The
[reproduction guide](binary-first/apps/REPRODUCE.md) explains the full
native and C replay and how to repeat the 180 guest boots. The
[clean-checkout logs](binary-first/verification/README.md) record the
rebuilds of each version.

Use `app.py write` for the latest release and `app.py recover` to
obtain a C equivalent. Use `python3 -B -m bulk.write` for
[up to 256 table applications at once](binary-first/apps/bulk/README.md).
Existing experiments depend on exact hashes. Preserve their files
and use a new directory and schedule for follow-up trials.

The [third table writer](binary-first/apps/table/README.md) reversed
the earlier loss to GCC on most primary queries. GCC still won seven
of eight workflows on the complete large symbol index. Other open
questions include kernel admission cost when most messages are valid
and the cost of independent validation for previously unseen batches.

## Earlier overview

The [interactive progress report](docs/Progress.html) puts the earlier
binary and Linux results on one offline page. From the checkout root,
run `python3 -B docs/progress.py --verify` to regenerate it in memory
from the recorded measurements and check the published bytes.

## Binary-first experiments

Start with the [twenty methods](binary-first/INNOVATIONS.md) and
[native reproduction guide](binary-first/lab/README.md). A complete
Linux x86-64 example, the three trained neural models, the native writers
and [four timing experiments](binary-first/lab/SPEED.md) are documented
under `binary-first/lab`. The [fifth experiment](binary-first/lanes/README.md)
measures whether a second writer can pay for its own cost by generating
packed arithmetic. The [batch writer](binary-first/batch/README.md)
combines the two models in one native executable and generates up to
256 separate programs in one call. Its [sixth timing study](binary-first/batch/README.md#what-gets-faster)
separates a 73.08× creation speedup in memory from a 1.74× speedup
with individual file and execution checks. Both compare the same
writer called at different batch sizes. The [offline prompt editor](binary-first/studio/Word-Writer.html)
can download all three writers and reproduce their files in the browser.
The [seventh study](binary-first/check/README.md#how-long-did-generation-and-checking-take)
added a directly encoded checker. It gave a 3.42× gain over equivalent
Python checks at 256 files including generation. Python was quicker at
one file. Both checks take independent curves and leave actual file
execution to a separate step.

Try the [controlled prompt writer](binary-first/words/README.md),
the [stateful stream learner](binary-first/streams/README.md) or
[three offline browser editors](binary-first/studio/README.md).
Run `python3 -B binary-first/replay.py --history` from a trusted full
Git checkout for the combined local checks.
The [desktop program](binary-first/README.md) is the separate prompt and
GUI round-trip experiment. Instructions for the independently built
Linux workload studies follow below.

## Five prospective Linux studies, 1 January 2027

Read the [six-release report](hyperscale/WORKLOAD_RESULTS.md) first.
It links the protocols, 902 measured comparisons and eight prespecified
model contrasts. Download [the offline explorer](hyperscale/decisions/Workload-Evidence.html)
to inspect each cycle and compare job errors with suite averages.
The [shortlist analysis](hyperscale/decisions/README.md) covers four
6.12 releases. The [calibration experiment](hyperscale/crossseries/README.md)
and [unfamiliar jobs](hyperscale/workloads/README.md) cover 6.14.11 and
6.13.12 respectively.

For a clean replay, follow [the setup guide](hyperscale/unseen/REPRODUCE.md).
Use a full-history clone for `python3 -B -m hyperscale.timeline --verify`
and run `python3 -B -m hyperscale.release verify` to check the evidence.
The [release record](hyperscale/release.json) identifies the exact
`artifacts` commit for reconstructing the 147 boot images and verifying
all six upstream source archives. Keep raw measurements and locked
forecasts unchanged. Give any new experiment a separate results directory
and publish its criteria before collecting outcomes.

The separate `python3 -B -m hyperscale.release gate` command is expected
to return **2**. All five studies missed at least one criterion. The
largest unresolved problems include errors on Node Exporter, missed
job-level increases and dependence on the chosen workload mix. Retain
real tests and treat the forecasts as research estimates.

## Linux execution fields, 30 December 2026

Start with the [Linux field study](hyperscale/linux_field/README.md). It
adds measured workload fields for 14 existing x86-64 builds, nine historical
comparisons and eight new `base` and `tuned` pairs. The earlier systems
journal still tracks the same builds. New evidence for this study lives in
[its own results directory](hyperscale/linux_field/results).

From the repository root, run `python3 -B -m hyperscale.linux_field.study verify`
and `python3 -B -m hyperscale.linux_field.audit`. The first command checks
the original model, trial identities and results. The second independently
recalculates the forecasts from the raw counters and profile tables.
For a changed model, preserve the original hashes and use a new study
directory. Test future generalization with separately collected boots.

## Systems checkpoint on 29 December 2026 at 09:54 UTC

Use the measured files and the journal to check later progress.

## What is complete

- The [synthetic exercises](README.md#earlier-studies) and [sorting lab](kernel-lab/README.md) are complete.
- The systems experiment has **28 registered builds** through `armplus`. Its [journal](kernel-system/models/ledger.jsonl) ends at `c63005e0cc764978c4cb0f076011e54ccc87233eeee3e878d45938b711d90551`. The current [report](kernel-system/REPORT.md) and [workload dashboard](kernel-system/Workload-Results.html) were built after the previous 27-build checkpoint.
- The [wide x86-64 comparison](kernel-system/results/wide-workloads.csv) measured 49 workloads across four suites. The three source changes used on their own reduced main-panel kernel instructions by 1.412%. The larger 7.472% result includes compiler feedback and inlining. Keep those comparisons separate.
- The wider ARM64 reference has 1,998 modules. The first-appearance model selected 10,485 correct file and line pairs from 10,534 proposals, versus 10,123 for the opening brace. In the [confidence study](kernel-system/results/entry-confidence.json), 2 of 3,916 proposals at or above 99.96% were wrong. These were development data.
- The second ARM64 build completed seven paired runs and profiling. The 35-job median fell 1.487% in kernel instructions and 0.225% including userspace. The remaining 21 jobs after excluding monitoring and utilities rose 0.759% in the kernel. The two-vCPU audit and journal registration are separate steps. RISC-V compilation and independent x86-64 rebuilds are in progress. The `fieldmix` kernel compiled. Its guest confirmation is pending.

## Check this snapshot

The checkpoint includes 28 registered builds and two compiled candidates. All 40,994 distinct files referenced by those 28 journal entries were checked locally. The [compact explorer](kernel-system/Kernel-Lens-Compact.html) and the workload dashboard cover the 27-build report. Open the explorer locally or try the following query from the repository root with Node.js 24.

```sh
node kernel-system/ask.js --binary kernel-system/builds/stack/bzImage 'Where is start_kernel?'
```

It should identify the stack build and resolve the compiler entry to `init/main.c:888`. The source archives on the companion branch were restored from a clean remote checkout and compared byte for byte with the original inputs.

## What to do next

1. Validate the wider ARM64 treatment and register `armplusstack`. Keep incomplete trials out of the model. Update the file ranker and forecast returning and new source entries before registering `rvbase`.
2. Preserve the [confidence policy](kernel-system/models/entry-confidence/plan.json). Freeze the RISC-V confidence scores before registration. Run the same workload panel, KUnit, profiling and filesystem checks on both RISC-V builds. Only measured results can enter the journal.
3. Run the [combined reporting experiment](kernel-system/tools/mix_study.py). Keep the two parent changes and release build as independent controls. Record unfavorable results as well as improvements.
4. Check every module in the independent wide rebuild. One earlier attempt reproduced the boot image but failed the full comparison. Only an exact comparison of all recorded fields is a reproducible build.
5. Regenerate reports and both explorers, then run the complete evidence and browser checks. The latest successful generated page can lag the journal. See [the replay instructions](kernel-system/README.md#repeat-the-experiment).

## How to resume safely

A Git checkout preserves the project and recorded data. A running VM or compiler process cannot be restored from Git. In a continuing workspace, check active jobs and the journal before running another phase. Use only one writer per kernel source tree. On another machine, use the documented clean lab procedure in a fresh directory. It constructs the required guests and object directories. Avoid treating an incomplete run as evidence.

```sh
cd kernel-system
python3 - <<'PY'
from pathlib import Path
import json
rows = [json.loads(line) for line in Path("models/ledger.jsonl").read_text().splitlines()]
print(len(rows), rows[-1]["build"], rows[-1]["hash"])
PY
```

To restore the large inputs from a normal Git clone, run these commands from the repository root. The restore tool refuses to replace a different file. It verifies every part and then the full file. A GitHub source ZIP contains only one branch, so use a Git clone for this step.

```sh
git fetch origin artifacts:refs/remotes/origin/artifacts
python3 restore.py --list
python3 restore.py --group source
```

The two [Linux source archives](https://github.com/ornab74/kernel-lens-private-new/tree/artifacts) contain the same upstream TAR. Their compressed hashes differ. Use the exact files for verification.

| Path | SHA-256 |
|---|---|
| `kernel-system/linux-6.12.123.tar.gz` | `3cff9c72a80503f9a7ba546794b72705d31a0e81578b13a237983b9f38432d30` |
| `kernel-lab/linux-6.12.123.tar.xz` | `392e4f76ff9c70efabf4dc6d35ed340934b8b8c58e1c02fe8e19c53d842d37d5` |

The machines ran under software emulation without changing the host kernel. A Linux source inventory does not imply every path ran. The wide instrumented run measured 54,162 of 1,069,903 measurable lines. The model rates compiler locations and predicts workload behavior. It cannot certify software safety or production performance.
