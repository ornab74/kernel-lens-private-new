# What one more build taught us on Linux 6.14.11

**Measuring one build helped on average. The improvement came mostly
from one workload suite.** Across twelve other builds, mean absolute
error fell from 0.692988 to 0.573967 percentage points after calibration,
a 17.2% reduction. A simpler method that copied the same residual to all
builds was too close statistically to rule out. Neither model met the
Node Exporter accuracy requirement.

[Plan](PLAN.md) · [Mathematics](METHODS.md) · [Portable reader](READER.md)
· [All 144 comparisons](evidence/pairs.json) · [Complete results](evidence/results.json)

## Two predictions, both made before the test

The earlier studies changed the build or patch release within Linux
6.12. Here we moved to a new series compatible with the seven existing
performance edits. We kept the compiler environment, workload software
and x86-64 QEMU setup. Compatibility influenced release selection.
This is one test of transfer to a different kernel series.

1. Train on 698 comparisons from four Linux 6.12 releases. Use the
   unmodified Linux 6.14.11 image to measure job counts and function
   activity. Weight source releases equally and learn one correction
   per job with regularization. The model can use either edit indicators
   or indicators weighted by exposure. Select the ensemble by leaving
   each source release out in turn.
2. [Publish the initial forecasts](https://github.com/ornab74/kernel-lens-private-new/commit/fc7ae156c0bb6fd8eb78eaf80418a973453f8793)
   for all thirteen changes. Test the portable reader on restored files.
   Its [52 suite and 637 job estimates](evidence/cold-reader.json) matched
   the numerical forecasts to within 0.00000001 percentage points.
3. Measure only `mib-pair-bv`, once per suite with a new unmodified
   control. Update related coefficients in proportion to their shared
   contribution, with less weight when reference counts vary more.
   [Publish that update](https://github.com/ornab74/kernel-lens-private-new/commit/47d5377cb107b23c593fe943221fd1ec717a686c)
   for the twelve remaining builds. The [second reader](evidence/updated-reader.json)
   reproduced 48 suite and 588 job forecasts to the same tolerance.
4. Run the twelve targets in three cycles per suite. Each group of
   three candidates shares one new reference guest. Score the two sets
   of predictions against exactly the same evaluation runs.

The [244 guests](evidence) comprise 16 reference runs, eight calibration
guests, 192 evaluation guests and 28 correctness guests. All passed
the collection checks. Each of fourteen kernels ran KUnit and a
two-vCPU memory and swap audit. The new stock kernel reported 150
KUnit passes in 14 suites with no skips. Its test inventory and schema
digests differed from those of the previous series. We used the new
stock inventory for all changed builds and preserved the [differences](evidence/contracts.json).

## How much did prediction improve?

The unit of prediction is percentage change in the suite total of
guest kernel instructions relative to the assigned reference. Error
is absolute distance from this observation in **percentage points**.
Each suite has 36 comparisons. The last row gives equal weight to
each suite. Negative observed changes mean fewer guest instructions.

| Suite | Median observed | Zero change | Historical median | Refit | Initial | Copy residual | Updated |
|---|---:|---:|---:|---:|---:|---:|---:|
| Standard | −1.2721% | 1.243908 | 0.956105 | 0.094995 | 0.093101 | 0.224312 | 0.118025 |
| Applications | −0.3449% | 0.323845 | 0.100820 | 0.131881 | 0.134744 | 0.120904 | 0.088140 |
| Node Exporter | −4.7261% | 5.288165 | 5.126297 | 2.285868 | 2.405563 | 2.287303 | 1.950928 |
| PostgreSQL | −0.4418% | 0.429321 | 0.196060 | 0.142363 | 0.138544 | 0.144763 | 0.138776 |
| **Mean error** | — | **1.821310** | **1.594821** | **0.663777** | **0.692988** | **0.694320** | **0.573967** |

The refit uses the previous learner on the same 698 training comparisons.
The initial model, labeled `cold` in the files, had **4.4% more error**
than the refit. The primary target of a 10% reduction failed. It did beat
both historical median and zero change on average. A stronger baseline
changed the conclusion.

| Contrast | Error reduction in points | Paired 95% interval |
|---|---:|---:|
| Initial over refit | −0.029211 | −0.068865 to +0.010772 |
| Updated over initial | +0.119021 | +0.062668 to +0.171620 |
| Updated over copied residual | +0.120353 | −0.120269 to +0.341481 |
| Updated over refit | +0.089809 | +0.022738 to +0.155893 |

These intervals keep the three siblings and shared control together
in 10,000 resamples within suite and cycle. They condition on a single
calibration result, reference, software stack, host and training fit.
The comparison against the refit in the last row gives the updated
method access to a measurement that the refit did not have.

## Where the improvement came from

On Node Exporter the [calibration build](evidence/update-lock.json)
had a measured change of −9.8997% against a forecast of −6.2463%.
The update improved mean error by 0.454635 points on that suite.
When the suite was omitted the overall advantage over the initial
forecast dropped to 0.00715 points. All deletions of a complete
cycle, reporting choice, suite or memory combination left that
particular gain positive.

That result still leaves serious misses. Both models got the direction
wrong in 12 of 36 Node Exporter comparisons and 2 of 36 PostgreSQL
comparisons. In cycle 1, block 2 on Node Exporter, `pair-sfv` used
4.524812% fewer kernel instructions. The updated model had predicted
an increase of 0.091820%. The 1.950928-point updated mean error on
this suite exceeded the 0.50-point ceiling. On the standard suite,
calibration made the mean error worse even though all 36 signs were
correct both times.

The model therefore stays **research only**. No test may be skipped
on this evidence. The question of first exposure to new jobs is tested
separately in the [Linux 6.13.12 workflow study](../workloads/PLAN.md).

## Verify

Use the [reproduction environment](../unseen/REPRODUCE.md) from the
checkout root. The final command exits 2 on the published results
because five predictive criteria failed.

```sh
python3 -B -m hyperscale.crossseries.study verify
python3 -B -m hyperscale.crossseries.audit --scores
python3 -B -m hyperscale.crossseries.portable cold --verify
python3 -B -m hyperscale.crossseries.portable updated --verify
python3 -B -m hyperscale.crossseries.study gate
```
