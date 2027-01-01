# Comparing evidence across the five studies

This supplementary analysis is specified while the first study is
collecting data, after observing measurement failures and before looking
at accepted candidate outcomes. It leaves each study's hypotheses,
analysis, forecast and eligibility rules intact. Its purpose is to
limit the risk of singling out a favorable comparison among several
model generations.

## Fixed comparisons

Use these eight contrasts on the five **original primary losses**.
Record the MAE of every available method, including the zero and historical
controls, on the same rows. Keep one row per study. Loss units are
percentage points of guest kernel instruction change.

| Study | Loss and comparisons | Proposed method | Comparison methods |
|---|---|---|---|
| New builds on 6.12.123 and 6.12.122 | Standard suite, 240 | Field | Standalone sum |
| Transfer to 6.12.100 | New standard combinations only, 72 | Updated field | Frozen field and reprofiled field |
| Forward to 6.12.124 | Equal weight per suite, 206 | Ensemble | Reprofiled field and updated field |
| Transfer to 6.14.11 | Equal weight per suite, 144 | Cold model | Refitted forward model |
| New jobs on 6.13.12 | Equal weight per job, 60 comparisons of eight jobs | Transfer model | Reprofiled field and zero |

The final job-level loss counts each of the eight job errors once in
each candidate comparison. Within a suite, weight each candidate run
equally. Use only the registered primary populations. Keep anchors and
all other secondary comparisons in their original reports.

For each contrast, compute gain as comparator MAE minus model MAE and
report the gain relative to comparator MAE when positive denominators
permit. A positive difference favors the proposed model. Never pool
MAEs across these studies. Their endpoints, baselines and degrees of
training differ. Later fits explicitly use earlier measurements.

## Uncertainty

Draw 80,000 paired bootstrap replicates, always keeping a control,
all its candidate siblings and every job together. Resample whole
blocks with replacement, preserving their number within each combination
of release, suite and cycle. For the forward standard suite also preserve
the small and large edit strata. Use the fixed PCG64 sequence seeded
by the study name in [synthesis.py](synthesis.py). Reuse each draw across
all contrasts for that study.

Use ordered gains at one-based ranks 2,000 and 78,000 for a 95%
interval and 250 and 79,750 for the wider 99.375% interval. The latter
divides the nominal 5% error allowance across the eight contrasts by
the Bonferroni rule. It makes no independence assumption *between*
contrasts. These percentile intervals are approximations. The number
of distinct blocks in some strata is small. Repetitions share a host,
software and inputs. The calculation conditions on earlier training,
reference profiles and the selected kernels. It gives no finite-sample
guarantee, evidence about a population of machines, or coverage for
other comparisons in the project.

Also recompute gain after deleting each entire reference block and
renormalizing within suites. Report both extremes. Flag any contrast
whose sign could depend on one block. Report all failed study checks
alongside the comparisons, including collection failures.

Regenerate the table, machine-readable summary and figure after the five
individual reports are complete.

```sh
python3 -B -m hyperscale.decisions.synthesis
python3 -B -m hyperscale.decisions.synthesis --verify
```
