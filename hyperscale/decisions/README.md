# Which kernel would you measure first?

**Three candidates were enough to match the full list in four recorded
selection exercises.** The same forecasts missed all 36 cases where
a job's mean kernel instruction count increased by more than 0.5%.
These results support prioritizing experiments while retaining every
required test.

[Download the offline explorer](Workload-Evidence.html) · [Five studies](../WORKLOAD_RESULTS.md)
· [Shortlist design](PLAN.md) · [Forward extension](FORWARD.md)
· [Statistical comparisons](SYNTHESIS.md)

## Try it

On GitHub, use **Download raw file** for the HTML above, then open the
saved file in a browser. It contains the data, drawings and controls.
It makes no network requests. The plots cover six Linux releases,
22 release and workload selections, 902 comparisons and 20,122 paired
job observations. They show x86-64 guest kernel instructions under
QEMU TCG. Percentages below zero mean fewer instructions.

1. Choose **6.13.12**, **New workflows**, **Transfer**. Switch
   **Compare errors for** between suite totals and individual jobs.
   The mean absolute error rises from 0.1232 to 0.3702 percentage
   points. Large opposing errors can cancel inside a total.
2. Leave **Increase above** at **+0.50%**. The 28 missed increases count
   *individual observations*. Click **Inspect this cycle** to select
   `mib-sf` in cycle 1. Git with metrics moved in the opposite direction
   from the prediction. Select another cycle to compare with the same
   prediction against a different control.
3. Under **What drives this job’s forecast?** choose the same workflow
   to see each contributing event and edit. These terms add up to the
   model estimate. The observed discrepancy has no measured breakdown
   by cause.
4. Switch to **6.14.11** and **Node Exporter**. Compare **Cold** and
   **Updated**. The second method has seen one calibration build.
   The scatterplot uses a mean per build. The error summary scores
   each comparison before averaging.

The threshold check flags a forecast or observation only when it is
strictly above the chosen value. A detection requires both to cross.
A miss has only the observation above it. A false alarm has only the
forecast above it. This interactive analysis is descriptive. Changing the
threshold leaves the recorded studies and their conclusions intact.

## Would a shorter list have changed the result?

This separate, predeclared analysis uses the standard suite on four
6.12 releases. Each method ranked builds from lowest to highest predicted
instruction use before seeing their measurements. For each held-out
cycle, it chose the shortlisted build with the lowest average measured
change in the other cycles. We scored the choice on the hidden cycle.
The [calculation](study.py) averages over ties at the cutoff and
compares with the exact expectation for a uniformly random shortlist.

| Linux | Forecast | Candidates | Best of 1 | Best of 3 | Best of all | Advantage of 3 over random 3 |
|---|---|---:|---:|---:|---:|---:|
| [6.12.100](results/6.12.100.json) | Updated | 24 | −2.1365% | −2.1365% | −2.1365% | 0.4117 pp |
| [6.12.122](results/6.12.122.json) | Field | 24 | −1.7150% | −1.7714% | −1.7714% | 0.2647 pp |
| [6.12.123](results/6.12.123.json) | Field | 24 | −1.8019% | −1.8019% | −1.8019% | 0.2842 pp |
| [6.12.124](results/6.12.124.json) | Ensemble | 38 | −2.0175% | −2.0175% | −2.0175% | 0.4589 pp |

Each percentage is the mean measured change on unseen cycles for
the policy in that column. The last column is in percentage points.
The three-candidate lists tied the all-candidate policy in these
comparisons. On 6.12.122 a one-candidate list gave up 0.0563 points.
The all-candidate policy also chooses from noisy measurements. The
exercise gives no guarantee of finding the true best build.

We actually ran **all** candidates. This calculation counts how many
distinct builds would need confirmation in a selection procedure.
It excludes training, profile collection, controls, repetitions,
build work and correctness checks. It cannot establish a reduction in
elapsed test time.

## What gets lost in a suite average?

Here each of 110 build and release combinations contributes 35 job
means, one per standard job. Of these 3,850 means, 36 exceeded +0.5%
in guest kernel instructions. The designated forecasts predicted zero
or a decrease for 32 and a smaller increase for four. The highest
forecast among those 36 was +0.1758%. These are **means over cycles**,
a different unit from the interactive threshold counts above.

| Linux | Mean, all 35 jobs | Mean, 21 jobs | Mean, 21 jobs including userspace | Job means above +0.5% |
|---|---:|---:|---:|---:|
| 6.12.100 | −1.2143% | −0.4448% | −0.0829% | 13 |
| 6.12.122 | −1.0499% | −0.2938% | −0.0509% | 3 |
| 6.12.123 | −1.0681% | −0.3276% | −0.0621% | 9 |
| 6.12.124 | −1.0996% | −0.2967% | −0.0516% | 11 |

Each entry in the three middle columns averages changes in the ratio
of suite totals across candidates. The 21-job mix removes the monitor
and utility groups. On 6.12.124 that exclusion reversed the direction
of the total kernel change for four builds. The workload distribution
matters even when a model ranks the original suite well.

## Reproduce

Run from the repository root in the [replay environment](../unseen/REPRODUCE.md).
The final optional command also needs Playwright and Chromium. It
compares the displayed counts and selected examples with independent
counts for 1,170 threshold settings, tests widths from 320 to 1,280
pixels and rejects page errors or network requests.

```sh
python3 -B -m hyperscale.decisions.study verify
python3 -B -m hyperscale.decisions.synthesis --verify
python3 -B -m hyperscale.decisions.figures --verify
python3 -B -m hyperscale.decisions.view --verify
python3 -B -m hyperscale.decisions.check_view
```
