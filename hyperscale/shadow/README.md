# Operating the offline forecast reader

The reader is a Python zip application. It hashes the input file, checks
that both the binary and the requested suite have measured coverage, and
applies the learned rates to reference workloads. It reads no candidate
counters to make that forecast. The kernel image is never unpacked or
executed. Python 3.12 with its standard library is sufficient for the
portable reader. Packaging and evidence replay also need NumPy.

## What the published reader does

The [97,838-byte archive](lens.pyz) covers 116 changed Linux 6.12
images, 188 verified combinations of image and suite, and 4,396 job
estimates. The [manifest](lens.json) records the failed study checks.
**All 188 default requests returned an abstention.** A user can
explicitly request research values. None of these results authorizes
a rollout.

The [qualification record](timing.json) checks withdrawal, restored
access, detection of a changed image, a suite without measurements
and deterministic repeat answers. For a quick check from a trusted
repository root, run

```sh
python3 -I -S hyperscale/shadow/lens.pyz --self-test
```

### Cost of requesting a research value

| Measurement | Observations | Median elapsed | p95 elapsed |
|---|---:|---:|---:|
| Detailed projection given an image digest | 5,640 | 0.826 ms | 2.990 ms |
| Hashing one cached 14,419,456-byte image | 30 | 18.150 ms | 20.937 ms |
| Fresh Python process with the cached image | 30 | 108.626 ms | 156.431 ms |

These are separate local measurements. The last row includes loading
the reader and checking the file. The first row assumes the caller
already has a trustworthy image identity. Neither the times nor the
identity check quantify forecast accuracy.

### What happened on fresh inputs

We [locked the responses](exercise/lock.json) before running 32 new
guests. Each of the 16 comparisons has its own newly measured control.
All 16 escalated for review because their study had missed its targets.
The monitor detected both individual suite misses above 0.50 points
and one wrong direction. The [results](exercise/results.json) include
the image and trial identities, forecasts and measured outcomes.
There were no rejected attempts or reused evaluation records.

| Linux and change | Standard | Applications | Node Exporter | PostgreSQL |
|---|---:|---:|---:|---:|
| 6.12.123 `stock-sf` | 0.1330 | 0.0532 | 0.0041 | 0.2687 |
| 6.12.122 `digits-bv` | 0.1096 | 0.1349 | 0.0520 | 0.2843 |
| 6.12.100 `pair-sfv` | 0.0312 | 0.0134 | **2.1551** | 0.1574 |
| 6.12.124 `mib-sbv` | 0.0139 | 0.0247 | **0.6164** | 0.0910 |

The entries are absolute suite errors in percentage points. On
6.12.100 the Node Exporter forecast was −0.3148% and the measured
change was +1.8403%. A different risk appears in the top row. The
6.12.123 Node Exporter suite error was just 0.0041 points, yet its
`netprobe` job missed by 5.4250 points. In 15 of the 16 comparisons,
at least one job missed by more than 0.50 points. This last count is
descriptive and does not change the [registered alert rules](DRILL.md).
This exercise validates the local review path. It provides no
evidence of recovery from a failed live deployment.

## Build and verify

Use a trusted checkout and the [replay environment](../unseen/REPRODUCE.md).
The packager verifies all three experiments, their numerical audits and
the historical uncertainty analysis. It compares every output against the
locked point estimates and tests the standalone program with site packages
disabled. Any discrepancy aborts packaging. Rebuilding the same data
produces the same archive bytes.

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
bundle="$work/lens.pyz"
python3 -B -m hyperscale.shadow.package "$bundle"
python3 -B -m hyperscale.shadow.package "$bundle" --verify
python3 -I -S "$bundle" --self-test
python3 -I -S "$bundle" --list
```

Check the archive hash against the adjacent `lens.json` from the trusted
revision before executing it. The embedded digest checks the data against
the reader. An attacker who could replace both files could replace the
digest too. There is no external signing authority in this lab.

## Inference

Use an original or [restored](../unseen/REPRODUCE.md#restore-exact-images-and-source)
boot image. The suite is one of `standard`, `applications`, `exporter` or
`postgres`. Only combinations actually evaluated are eligible. We do not
interpolate a new workload mixture.

```sh
image="$work/images-6.12.123/stock-sf"
python3 -I -S "$bundle" --image "$image" --panel standard --jobs
```

The response is one JSON line. A negative `change_pct` means fewer guest
kernel instructions over that specific suite. The model also lists signed
instruction effects by term. The original study has a historical band
on its standard suite. The forward study uses a separate diagnostic
based on omitting previous release comparisons, available for each
of its four suites. The 6.12.100 study has no band.
A band containing zero withholds the
direction. Its width is not a probability of correctness.

| Exit | Status | Required behavior |
|---|---|---|
| 0 | `lab_shadow` | Log the estimate separately and perform the actual measurement |
| 0 | `research_only` | Use only for analysis, including study failures |
| 0 | `verified` or `scope` | Self-test or inventory output |
| 3 | `abstain` | Ignore any older estimate for this request and measure directly |
| 4 | `error` | Quarantine this input or bundle and verify the distribution |
| Other | No trusted result | Treat as unavailable and use measurement |

When a study misses a predeclared target, default requests for its images
abstain. An explicit `--research` request can inspect the original point
forecast. This option cannot enable an unknown image, untested panel or
disabled reader. Neither scoring nor the research path approves a change.

## Compare with a measurement

Supply separate original `kernel-system/tools/run.py` measurement outputs,
one from the matching clean reference and one from the candidate. The
monitor validates the runtime, image identity, serial checks, ordered
intervals and guest counters. Use fresh trial directories. Reusing a
published observation requires its exact original partner and produces
`overlaps_evaluation=true`. Historical training and setup observations
are refused. The [operational exercise](DRILL.md) specifies the fresh
measurements used for acceptance.

```sh
python3 -B -m hyperscale.shadow.monitor "$bundle" --image "$image" \
    --reference "$work/new-reference" --candidate "$work/new-candidate" \
    --record "$work/observation.json"
```

The monitor reports the change, absolute error and largest job miss.
Missed study targets, a wrong direction, an individual error above 0.50
percentage points or a miss outside a registered error band trigger
review and exit 3. This individual observation alert is separate from the
predeclared distributional thresholds. A quiet monitor cannot establish
production safety. For repeated observations, monitor error by release,
job and shared-control block. Do not train on a pending evaluation.

## Withdraw and restore

Set `KERNEL_LENS_DISABLE` in the calling environment to withhold all
responses, including explicit research requests. Its presence is enough,
even with an empty value. The portable reader checks it before opening
the image. Continue direct measurements during an investigation.

```sh
KERNEL_LENS_DISABLE=1 python3 -I -S "$bundle" --image "$image" --research
```

Expect exit 3 and reason `operator_disabled`. To restore a previously
verified lab version, select the immutable archive and matching manifest
from the trusted revision. Check the archive hash, test it in an isolated
process without the disable variable, then repeat the paired measurement
check before using it again. Keep the caller disabled if any check fails.

The qualification command exercises the actual CLI with a registered
image, a one-byte change, an unknown suite, withdrawal and reactivation.
It measures in-process prediction, cached image hashing and fresh Python
invocation separately. Use a fresh output path for each timing run.

```sh
python3 -B -m hyperscale.shadow.qualify "$bundle" --image "$image" \
    --rounds 30 --record "$work/timing.json"
```

The test checks local behavior. A production qualification would also
need representative hardware and traffic, a trusted release channel,
decision owners, budgets for missed regressions, and live withdrawal and
recovery drills with the consuming service.
