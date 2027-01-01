# Did the first 240 measurements improve predictions on Linux 6.12.100?

**The update missed its primary target.** On the 72 comparisons for
new combinations of edits, the original field had a mean absolute
error of 0.071091 percentage points. After learning from earlier
measurements the error was 0.071117. The paired gain was −0.000026
points, with a 95% interval spanning −0.004895 to +0.004977.
The data leave room for a small change in either direction.

This second study used an earlier patch release in the same Linux
series. The [first study](../unseen/README.md) evaluated the same
24 recipes on two neighboring releases. Here the new ingredients were
a different version, a fresh stock reference and **24 new combinations**
of the same seven performance edits. Six previously measured recipes
were also built as anchors. They help distinguish release transfer from
generalization to new combinations.

## What changed in the model?

The original model represents each job as a set of events. Its
prediction sums estimated changes in instruction count over those
events. The reference-only model updates event counts and denominators
using the new stock build. The learned update also adjusts the cost
of each of 14 event categories using 240 earlier candidate/control
comparisons on the standard suite.

We held out each recipe across both earlier releases, removing other
candidates that shared a held-out control. In each of 24 folds we
tested 16 pairs of penalty settings. The selected model permitted
shared adjustments and set all job-specific adjustments to zero.
An independent numerical implementation repeated **384 fits** and
checked all 360 suite forecasts and their underlying job values.

[Study registration](https://github.com/ornab74/kernel-lens-private-new/commit/2449b92)
· [Derivation](METHODS.md) · [Fitted multipliers](evidence/update.json)
· [Forecasts published before evaluation](https://github.com/ornab74/kernel-lens-private-new/commit/788b51e)
· [Independent audit](audit.py)

## Results by workload

The second numeric column is the median observed percentage change
in guest kernel instructions. A decrease means fewer instructions.
All remaining columns are mean absolute forecast errors in percentage
points. Lower error is better. The last column scores individual jobs
before their errors can cancel inside the suite.

| Group | Pairs | Median change | Zero | Historical | Original field | New stock only | Updated | Updated by job |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Standard, new | 72 | −1.161% | 1.2143 | 0.9306 | 0.0711 | 0.0712 | 0.0711 | 0.3149 |
| Standard, anchors | 18 | −0.934% | 1.0035 | 0.7266 | 0.0575 | 0.0575 | 0.0656 | 0.2885 |
| Applications | 18 | −0.510% | 0.4189 | 0.2617 | 0.0706 | 0.0706 | 0.0697 | 0.3639 |
| Node Exporter | 18 | −2.664% | 3.5725 | 3.4399 | 1.1572 | 1.1575 | 1.1540 | 2.2852 |
| PostgreSQL | 18 | −0.579% | 0.5333 | 0.3183 | 0.1466 | 0.1435 | 0.1361 | 0.3759 |

On the primary sample the updated field beat the sum of standalone
effects by 0.040414 points. The interval was +0.012625 to +0.068706
points. The gain over the original field changed sign when different
measurement cycles were omitted. We used the registered 10,000
resamples of 24 blocks, keeping shared controls together within cycles.
The interval estimates apply to this design.

All 72 primary observations favored the modified build. The update
got all those directions right. It got two of 18 directions wrong
in applications, four of 18 on Node Exporter, and one of 18 on
PostgreSQL. The monitoring error of 1.1540 points exceeded the
required 0.5 points. See [all nine predictors](evidence/results.json)
and [every pair](evidence/pairs.json).

## What an engineer could have missed

On the 24 new recipes, the mean change across recipes was **−1.214%**
for kernel instructions and **−0.278%** including userspace.
Excluding monitoring and utility jobs reduced these to −0.445% and
−0.083%. We observed 13 of 840 recipe/job means above a 0.5% increase.
The model forecast a decrease or zero change on all 13. For example,
the copy workload on `pair-sb` rose by 1.647% on average, while the
prediction was −0.046%. These are flags based on three repetitions,
without a significance test for each job.

In the [predeclared shortlist analysis](../decisions/PLAN.md), a
one-candidate policy achieved an average −2.136% held-out change.
The original field, the update and the simpler additive policy tied
on this measure. We measured every candidate. The policy comparison
estimates what ranking might have achieved with fewer confirmations.
It saved no executions in this experiment.

[Complete decision analysis](../decisions/results/6.12.100.json)
· [Control rejection and recovery](ATTEMPTS.md)

## Reproduce the result

The 31 kernel images were reconstructed from the published binary
differences. We used 16 stock-only setup guests, 192 evaluation
guests including 48 controls, and 62 quality checks. Each image
passed 150 KUnit tests across 14 suites. A separate two-CPU guest
per image validated 35 workload contracts and 24,576 memory pages.
One original measurement failed and remains archived. Even with a
complete accepted schedule, the attempt history failed its criterion.

From the repository root, with [the documented environment](../unseen/REPRODUCE.md),
run these commands. The last should return 2, reflecting the failed
criteria. Verification does not boot more guests.

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python3 -B -m hyperscale.transport.study verify
python3 -B -m hyperscale.transport.audit --scores
python3 -B -m hyperscale.recovery verify 6.12.100
python3 -B -m hyperscale.decisions.study verify --release 6.12.100
python3 -B -m hyperscale.transport.study gate
```

The [forward experiment](../forward/PLAN.md) reserves the other 38
combinations for a newer release and uses observations from all four
suites to fit a separate model. Both experiments use conventional
kernel builds in isolated QEMU guests. The results here do not
establish wall-clock speed on hardware or justify deployment.
