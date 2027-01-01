# Can a model forecast work it has never seen on a new Linux series?

**The original field transferred. Learning a correction did not improve
it.** On Linux 6.13.12 the chosen model cut average job error by 75.88%
against predicting zero change. Almost all that gain came from the four
jobs that also collected system metrics. The model missed every individual
increase above 0.5% in the evaluation. Keep running the applications.

[Protocol](PLAN.md) · [Estimator](METHODS.md) · [Pre-run lock](evidence/lock.json)
· [All predictions](evidence/forecasts.json) · [Paired counts](evidence/pairs.json)
· [Scores](evidence/results.json) · [Interactive comparison](../decisions/README.md)

## What was new?

The previous four experiments supplied 842 comparisons on five releases,
with 19,642 paired job observations. We held out a sixth release and
eight job definitions. The applications, compiler, machine and seven edits
have substantial overlap with the earlier experiments. The test asks
whether the same relationships carry over to new combinations of work.

The [guest program](application.py) runs each workflow once alone and
once with extra reads of process memory, TCP and protocol statistics.
It checks the actual outputs. Examples include the Git tree identity,
restored database rows, ledger balances and decompressed contents.
The added reads exercise code that several edits directly change. Their
frequency was chosen for the experiment and may differ substantially
from a real deployment.

One reference profile and three reference measurements supplied the
new workload inputs. The model uses the reference's function-entry
counts per kernel instruction. A change contributes when its required
edits are present and the reference ran the corresponding code. We
estimated corrections to those contributions with linear and saturating
terms. No fitted correction has a separate coefficient for a specific
job or release.

We compared 18 alternatives by withholding each of 12 earlier workload
families in turn. All 32 steps of the averaging procedure selected the
original event rates applied to the new reference profile. The
[independent least-squares calculation](audit.py) reproduced the votes
and estimates. Every new input density was within its training maximum.
That check alone could not guarantee an accurate forecast.

We [published the reader and forecasts](https://github.com/ornab74/kernel-lens-private-new/commit/50af2b6b17bced06ae65d25bf19c9152d6135f44)
before collecting any changed-image outcomes. The reader matched all
96 job forecasts and 12 suite totals exactly in the [saved comparison](evidence/workloads-reader.json).
It can recognize those images and replay the predictions without loading
a kernel. It requires a new evaluation for another image.

## What did the guests do?

Each of five cycles had four blocks. One unmodified guest in a block
served three changed guests. All four ran the same eight jobs. The 80
evaluation guests produced 640 measured job intervals, 60 comparisons
of whole suites and **480 paired job observations**. The data share only
20 control guests. The primary score gives each job in each comparison
equal weight. The suite score compares the sums of the instruction counts.

For a changed guest with count $C$ and its assigned reference count $B$,
the measured change is $100(C/B-1)$ percent. Error is the absolute
difference from the forecast, in percentage points. Lower is better.

| Forecast | Job MAE | Job 95th percentile | Suite MAE | Suite 95th percentile |
|---|---:|---:|---:|---:|
| Predict zero change | 1.535223 | 5.757905 | 1.242188 | 2.241895 |
| Historical median | 1.373557 | 5.464522 | 0.960213 | 1.948512 |
| Main effects alone | 0.396241 | 1.190505 | 0.154603 | 0.388732 |
| Original field with new profile | 0.370226 | 1.184087 | 0.123248 | 0.287813 |
| Selected transfer model | 0.370226 | 1.184087 | 0.123248 | 0.287813 |
| Learned from a zero prior | 0.369989 | 1.181682 | 0.117237 | 0.245193 |

The zero-prior learner estimates effects from earlier observations without
starting from the original event rates. It edged out the selected model
by 0.000237 points per job. The 95% interval for the selected model's
gain against that learner was −0.003999 to +0.003651. Its suite gain was
−0.006011 points with an interval from −0.011499 to −0.001015. We kept
the original selection for all reported tests.

The primary gain against zero change was **1.164997 points**, with a 95%
interval from 1.005327 to 1.320855. Against the historical median the gain
was **1.003331 points** or 73.05%, with an interval from 0.852322 to
1.151887. Against the original field it was exactly zero. Both the
required 10% gain and the positive lower bound against the field failed.
The two suite error ceilings of 0.20 and 0.50 points passed.

The [scoring program](scoring.py) resampled whole control blocks 10,000
times within cycles. These intervals condition on this training set,
host, reference profile and job mix. Dropping each cycle in turn gave a
job MAE of 0.3536 to 0.3779 points. Dropping one workflow at a time gave
0.3027 to 0.4119. The median absolute difference between reference
suite totals in the same cycle was 0.0302 points on the percentage scale.

## Where did the gain come from?

Each cell below is an MAE in percentage points across 60 comparisons.
The last two columns compare the selected model on each version of
the same workflow. The middle pair of columns uses the same historical
median for all jobs.

| Workload | Zero, alone | Zero, metrics | Historical, alone | Historical, metrics | Model, alone | Model, metrics |
|---|---:|---:|---:|---:|---:|---:|
| Git bundle and clone | 0.3821 | 1.2157 | 0.2447 | 0.9593 | 0.2509 | 0.2396 |
| SQLite backup and restore | 0.6725 | 3.1594 | 0.5537 | 2.9685 | 0.5692 | 0.5763 |
| Redis transactions | 0.3166 | 2.7836 | 0.2795 | 2.5098 | 0.2705 | 0.3444 |
| Compressed CSV round trip | 0.5477 | 3.2041 | 0.5398 | 2.9332 | 0.5148 | 0.1961 |
| **Mean** | **0.4797** | **2.5907** | **0.4044** | **2.3427** | **0.4014** | **0.3391** |

The extra metric reads account for **96.64%** of the combined gain
against zero and **99.85%** of the gain against the historical median.
These descriptive shares divide the gain on the four jobs with metrics
by the sum of the two groups' gains. On applications alone the historical
median and selected model differ by only 0.0031 points. Git and SQLite
alone favored the historical median. Reporting only the overall relative
gain would give a misleading impression of performance on ordinary jobs.

## A failure you can inspect

All 60 suite totals used fewer guest kernel instructions than their
references. The median change was −1.2014%. At the job level **66 of 480
observations increased**, including 28 above +0.5%. All 96 forecasts
were negative. The 28 increases came from 20 distinct build and job
combinations. Fourteen crossed the threshold only once, four crossed
twice and two crossed three times. No combination's five-cycle mean
increase exceeded 0.5%. A missed individual observation alone does not
establish a persistent regression.

Open the [explorer](../decisions/Workload-Evidence.html) locally. Choose
Linux 6.13.12, the transfer model and +0.50%, then **Inspect this cycle**.
On `mib-sf` in cycle 1, block 4, Git with metrics ran 162,433,137 kernel
instructions against 159,316,787 on its control. The observed change
was **+1.9561%**. The forecast was **−1.9273%**, a 3.8833-point miss.
The entire suite still used 1.0291% fewer instructions. The other four
cycles of this same Git job showed decreases of 2.118%, 2.074%, 2.189%
and 1.996%. The records cannot identify the cause of the first result.

The following descriptive check uses the saved results only. It was
added after scoring and changes no registered criterion.

```sh
python3 -B - <<'PY'
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

root = Path("hyperscale/workloads/evidence")
load = lambda name: json.loads((root / (name + ".json")).read_text())
modes = load("results")["modes"]
for baseline in ("zero", "historical"):
    gain = [modes[key][baseline]["mae_pp"] - modes[key]["transfer"]["mae_pp"]
            for key in ("application", "with_metrics")]
    print(baseline, "share from metrics", f"{gain[1]/sum(gain):.2%}")
forecast = load("forecasts")["forecasts"]
groups = defaultdict(list)
for row in load("pairs"):
    for job, change in row["job_pct"].items():
        assert forecast[row["build"]]["job_pct"]["transfer"][job] < 0
        groups[row["build"], job].append(change)
assert len(groups) == 96 and all(len(v) == 5 for v in groups.values())
for threshold in (0, 0.5):
    frequencies = Counter(sum(y > threshold for y in v) for v in groups.values())
    print(threshold, "cycles per combination", sorted(frequencies.items()),
          "means above threshold", sum(mean(v) > threshold for v in groups.values()))
PY
```

## Correctness and replay

All 110 scheduled guests completed without a rejected attempt. Four
supplied the reference inputs, 80 measured the workflows and 26 checked
the 13 images. Each image passed 150 KUnit tests across 14 suites, with
zero skips, plus a two-vCPU memory and swap exercise. The [quality
record](evidence/quality.json) ties each result to a log. The checks
cover these configurations and workloads on one x86-64 QEMU TCG host.
They establish neither hardware latency nor general kernel correctness.

From the root of the [reproduction environment](../unseen/REPRODUCE.md),
run the following commands. The final command returns 2 for the two
failed prediction criteria. See the [reader instructions](READER.md)
for a query using a restored image.

```sh
python3 -B -m hyperscale.workloads.study verify
python3 -B -m hyperscale.workloads.portable --verify
python3 -I -S hyperscale/workloads/evidence/workloads.pyz --self-test
python3 -B -m hyperscale.workloads.study gate
```
