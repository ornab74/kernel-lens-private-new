# Forecasting 38 unseen combinations on Linux 6.12.124

**The model improved on the two earlier field estimates by about 4%.
The experiment required 10%.** A regression trained on the same data
without the field as its starting point had a smaller primary error.
All correctness runs passed their registered checks. Prediction errors
on Node Exporter and the failed model comparisons keep the reader in
research mode.

[Plan](PLAN.md) · [Methods](METHODS.md) · [Locked forecasts](evidence/forecasts.json)
· [Scores](evidence/results.json) · [Decision analysis](../decisions/results/6.12.124.json)

## The question

Seven existing performance edits generate a grid of 96 distinct
combinations. This includes the clean reference and accounts for
mutually exclusive choices. Ten combinations appeared in historical
training, 24 more in the [initial experiment](../unseen/README.md)
and another 24 in the [transfer study](../transport/README.md).
This experiment used the remaining 38 combinations on a later stable
release, Linux 6.12.124. The grid is complete across releases. Each
release tests only its designated combinations.

We built the 38 changed kernels and a reference using a conventional
Linux source build. The [registry](evidence/images-6.12.124.json)
identifies the images. All code sections were distinct from those in
the previous experimental cohorts. Restoring the original sources
reproduced the [starting image, debug binary and nine modules](evidence/return-to-stock-6.12.124.json).

## Before testing the changes

Each suite had a fresh clean-kernel profile and three clean measurements.
These 16 setup guests established event rates and job weights. They
were separate from the later evaluation controls.

The learner used 492 earlier comparisons, with 330 for the standard
suite and 54 per additional suite. It estimated how each of the seven
edits and two specified interactions changed the residual of the job
prediction. One candidate started from the event model, another from
zero. Measurements sharing a clean reference also share some of its
noise. The fit accounted for that dependence and removed all siblings
of held-out comparisons during validation.

[All 64 validation fits](evidence/corrections.json) and the [prediction
lock](evidence/lock.json) were published before target observations.
All eight model votes in each suite chose a field-based version. As a
result the mixture and the separately corrected field agree in this
test. The zero-prior fit was still evaluated on exactly the same
holdout. It is a useful check on the value of the field assumption.

## How large was the error?

We measured the percentage change in guest kernel instructions
relative to the clean control assigned to each block. The primary
loss gives each of the four suite means a quarter of the weight.
All entries below are mean absolute errors in percentage points.

| Suite | Comparisons | Historical median | New reference only | Earlier update | Zero-prior fit | New ensemble |
|---|---:|---:|---:|---:|---:|---:|
| Standard | 152 | 0.810209 | 0.068433 | 0.067444 | 0.068586 | 0.068557 |
| Applications | 18 | 0.250816 | 0.173949 | 0.171402 | 0.173106 | 0.169403 |
| Node Exporter | 18 | 3.601483 | 1.507209 | 1.505089 | 1.367332 | 1.434475 |
| PostgreSQL | 18 | 0.247453 | 0.174879 | 0.171515 | 0.168864 | 0.171759 |
| **Equal suite mean** | **206** | **1.227490** | **0.481117** | **0.478862** | **0.444472** | **0.461048** |

The ensemble lowered the primary error by 62.44% against the historical
median and 67.55% against predicting zero change. The more demanding
tests compare the ensemble with earlier models using the same new
reference information. We report the comparator loss minus the
ensemble loss. Positive values favor the ensemble.

| Comparator | Gain in points | 95% paired block interval | Relative reduction |
|---|---:|---:|---:|
| Earlier field with fresh reference | 0.020069 | [0.011422, 0.028735] | 4.17% |
| Earlier update with fresh reference | 0.017814 | [0.009185, 0.026517] | 3.72% |
| Zero-prior learner | −0.016577 | [−0.045169, 0.012982] | −3.73% |

The paired resampling used 10,000 draws of complete control blocks
within the registered strata. The intervals against both older
forecasts exclude zero, but neither gain is as large as required.
The third interval includes zero. There is no clear evidence here for
an incremental benefit from the field prior.

The main gain came from the hardest workload. Leaving out Node Exporter
reduced the gain over the earlier update to **0.000214 points**.
Even with its improvement, the exporter error was nearly three times
the 0.50-point threshold. Its worst absolute miss was 3.686927 points.
On the standard suite, the 95th percentile error was 0.174355 points
and all 152 directions were correct. Those comparisons reuse 38 image
identities and 44 shared controls.

## Would the model have helped choose a change?

The ensemble gave `mib-digits-bfv` the largest expected improvement,
2.011982% fewer guest kernel instructions. Its mean across four held-out
cycles was **2.017511% fewer**. Including userspace reduced this to
0.463406%. Removing monitoring and utility jobs reduced the kernel-only
change to 0.636542%, and the combined change to 0.120038%. The workload
mix substantially affects the conclusion.

The [shortlist experiment](../decisions/FORWARD.md) gave this choice
the same mean as a policy that considered all 38 changes. Several other
methods, including the simple sum, tied it. Every build was measured.
The shortlist describes a hypothetical policy and supplies no measured
CI time saving.

Across all 1,330 job and image combinations, eleven means increased by
more than half a percentage point. Nine involved the copy workload.
None of those eleven had a forecast above that threshold and seven had
nonpositive forecasts. Such observations need follow-up measurements
before interpreting them as real regressions. These misses show why a
small error in the suite total is insufficient to approve a change.

The [diagnostic bands](evidence/results.json) withheld a direction on
39 of the 206 comparisons. The other 167 directions were correct. Only
39 of the 44 standard blocks and five of the six exporter blocks had
every member inside the band. The bands were calibrated on earlier
releases and have no guarantee on a different machine.

## Audit the result

The [268 evaluation records](evidence/trials/6.12.124) include 206
candidate runs and 62 controls. The [78 quality records](evidence/quality.json)
cover 39 KUnit and 39 two-CPU audit guests. Each KUnit run reported 153
passes and one skip across 14 suites. Each audit checked 35 jobs and
24,576 pages. This cohort had no rejected attempt. No host kernel was
replaced. These are emulated instruction counts, with no physical
latency, throughput or power measurement.

From the repository root, run the following offline.

```sh
python3 -B -m hyperscale.forward.study check
python3 -B -m hyperscale.forward.study verify
python3 -B -m hyperscale.forward.audit --scores
python3 -B -m hyperscale.decisions.study verify --release 6.12.124
python3 -B -m hyperscale.forward.study gate
```

The final command returns **2** for the published evidence. It checks
eligibility separately from reproducibility. The [reproduction guide](../unseen/REPRODUCE.md)
describes how to reconstruct the inputs and repeat the workload runs.
