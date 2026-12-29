# How the evidence moves from a kernel build to a decision

## Measurement contract

The experiment studies Linux 6.12.123 generic array sorting. Its outcome is the **number of calls to a valid comparator** on the same input. If the original count is \(C_0\) and the candidate count is \(C_1\), the regression target is \(r=C_1/C_0\). Lower is better. A forecast of 0.20 and a measured ratio of 0.25 is a five percentage point error. Timing is independent of this target.

A behavioral observation includes the source variant, build, ordering direction, record count, order statistics of the input, baseline call count, candidate call count when measured, swap mode and a separate pass or fail verdict. The input features describe ordinary sorting work. No production event stream or live kernel state was used.

The invariant comes from the sorting contract. Keys must be in comparator order, every original ID must occur exactly once, and its key and payload must remain attached. Tests also exercise a custom swap callback and check guard bytes. Equality of records does not imply stability. Neither a prediction nor a previous implementation can waive these checks.

## 1. Compile and observe

Each x86-64 kernel is built with the same test configuration, serial console, DWARF 4 and KUnit. The baseline leaves the upstream algorithm unchanged. All builds use the same deterministic test workload. Standard builds compile the sort object at -Os. For the three -O2 controls only that object changes optimization level.

| Directory in bin | Implementation | Sort compiler setting |
|---|---|---|
| original | Upstream algorithm | -Os |
| ascending | Early exit for ordered arrays | -Os |
| monotone | Check both directions and reverse when necessary | -Os |
| guarded | Add a midpoint probe before scanning | -Os |
| control_o2 | Upstream control | -O2 |
| confirm_o2 | Two-direction check | -O2 |
| adaptive_o2 | At most one misplaced key | -O2 |
| adaptive | At most one misplaced key | -Os |
| targeted | Upstream plus separate optional functions | -Os |

Each shared matrix covers 16 templates × 37 lengths × 3 modes. The modes are ascending, descending, and ascending with a custom swap. Small arrays and custom swaps supply 880 control cases. The remaining 896 make up the initial learning set. The final image runs a second matrix for the hinted entry. The three compiler pairs reproduced identical comparison and custom-exchange counts.

The guest records deterministic work in a single virtual CPU under QEMU TCG. An automatic reboot after KUnit ends each test. A separate diagnostic build for each of the original and adaptive sources counted only nontrivial calls before a late init callback, prior to the tests. All six diagnostic boots recorded 204 keys, 1,507 comparisons and 1,054 exchanges. Three default-swap arrays were too small and one used a custom swap. There is no evidence of improved boot latency.

## 2. Select a candidate and revise the source

The first stage fits one depth-limited CART regressor per candidate. Inputs include log length, original calls per record, rise and fall counts, tie fraction, directional signs and where the first reversal occurs. Template IDs are absent. Both comparator directions stay together. Templates 3, 8, 12, 14 and 15 were excluded from training. The other eleven templates were held out one at a time during training.

The selection score is the mean out-of-fold ratio plus 0.15 times any positive excess of the worst measured training ratio above 1. The factor is an engineering preference. The option to keep the original algorithm scores 1. The two-direction candidate scored 0.7462. The midpoint check scored 0.7518. On the five withheld templates the midpoint check actually had the better mean ratio, 0.6568 versus 0.6680. The original choice was retained in the records.

A late adjacent inversion exposed the cost of scanning an almost-ordered run and then starting a full heapsort. The adaptive revision was designed after seeing this behavior. A successful scan can leave the run in order, reverse it or correct a single misplaced record. At the first inversion the code first checks whether the left neighbor could be removed. If that would leave the prefix out of order it tries the right neighbor instead. The remainder is verified before any write. Inserting the removed key into an already ordered run suffices by comparator transitivity. Failure falls back to the old algorithm. This is a human-designed code change informed by the runs.

## 3. Learn the evidence matrix and select measurements

The first adaptive pool holds 10,000 deterministic arrays, unique by complete rank pattern including ties. Keys are 32-bit unsigned integers. The generator provides sizes from 32 through 4,096. The original object executes once per case. Thus the experiment does require baseline work. The first 1,715 examples are available for measurement selection. The remaining 8,285 supply a withheld audit.

The process starts with 16 seeded examples, then selects seven batches of 16. Within each batch the score is the product of tree disagreement plus 0.03 and distance to the nearest selected example plus 0.01. Distance uses range-scaled features and root mean square coordinate difference. A newly selected point reduces the priority of nearby candidates. Prior forecasts from the initial three trees are among the features. The resulting 128 labels fit a 64-tree Extra Trees regressor.

For a query \(i\), measured example \(j\), and tree \(t\), let \(L_t(i)\) be the set of measured examples in the same terminal leaf as \(i\). With equally weighted, non-bootstrapped trees,

\[
A_{ij}=\frac{1}{T}\sum_{t=1}^{T}
\frac{\mathbf{1}\{j\in L_t(i)\}}{|L_t(i)|},
\qquad \widehat{r}_i=\sum_j A_{ij}r_j .
\]

Each row is nonnegative and sums to one. This is an exact representation of the fitted prediction, not a causal relationship. A single training example can influence many estimates. The model cannot use that influence as proof of correctness.

The first sparse matrix has shape 10,000 × 128. The refined matrix has shape 8,285 × 128. Column order is in the companion forest JSON and in results/queries.csv. Loading the sparse NPZ with SciPy and multiplying by the saved labels reproduces predictions to within \(10^{-12}\). The complete arrays are reconstructible from the seeds.

## 4. Audit the forecasts and learn from a miss

The pipeline saves the forecasts, their training inputs and a checksum record before running the candidate on withheld examples. The checksums support replay and accidental-change detection. They are not an external timestamp. The final audit deliberately executes all remaining arrays, even though only 128 candidate labels were needed to make the initial predictions.

The first audit had a mean absolute error of 8.33 points, a median of 1.06 and a 95th percentile of 62.93. A constant no-change prediction had mean error 37.11. The median error across 20 equally sized random training sets was 10.67. Those random comparisons are retrospective controls on one generated benchmark.

The worst miss, audit 3353, was a shifted block. One adjacent fall can describe either a single move or a displaced block. The next model adds bounded counts of order violations across two and three positions and relative gap features. It also switches to a non-bootstrapped random forest with a two-example leaf minimum. Both changes were made together, so the gain cannot be attributed to either one separately.

A newly generated rank-disjoint set contains 7,000 cases from the earlier generator and 1,285 from five additional families. The first and revised models use the same 128 labels.

| Cohort | Initial mean error | Revised mean error | Revised 95th percentile |
|---|---:|---:|---:|
| 7,000 fresh cases | 8.10 pp | 0.80 pp | 3.07 pp |
| 1,285 additional cases | 23.61 pp | 1.49 pp | 4.22 pp |
| All 8,285 | 10.51 pp | 0.91 pp | 3.38 pp |

The largest remaining error was 31.07 points on fresh 7302. The model expected 70.03% of baseline and observed 101.10%. Tree spread is a disagreement statistic. It has no calibrated probability interpretation. The generator groups are related and the observations are not independent samples from Linux systems.

## 5. Use the model only where its assumptions fit

After viewing the earlier results and a separate replay of Linux archive file sizes, the final patch leaves both original entry points unchanged. The alternative is available only to callers that explicitly opt in. A new offline rule looks at representative histories from the original design pool. It recommends the hint only with at least 32 examples, a forecast mean below 90% of baseline and a forecast 95th percentile no higher than 105%. Those thresholds express a preference for fewer individual regressions.

The final validation cohort is a third set of 8,285 rank-disjoint arrays. The routing decision sees the declared generator family only. It does not see the specific keys, the baseline cost or the new result. Both paths then run on that input. All 1,285 cases from unknown families use the ordinary path. Across the three stages there are 26,570 distinct rank patterns.

| Decision on the third set | Comparator calls | Fewer | Equal | More |
|---|---:|---:|---:|---:|
| Ordinary path for all | 201,869,695 | 0 | 8,285 | 0 |
| Hint for all | 142,250,938 | 2,917 | 0 | 5,368 |
| Historical family rule | 145,482,942 | 2,548 | 5,737 | 0 |

The rule sacrifices some aggregate savings for better individual results on this set. There is no estimate here of how often real callers have a reliable workload label. The experiment supplies this information. Mislabeling or changes in a workload can erase the benefit. The recommended fallback for an unknown or mixed workload is ordinary sorting.

The archive check used every directory containing 32–4,096 regular files, in archive order. File sizes formed the arrays. Among 5,396 parent directories with regular files, 578 qualified, totaling 49,588 keys. Baseline and ordinary calls both totaled 357,139. The adaptive and opt-in calls both totaled 359,977. No files were opened by the kernel during this replay.

## 6. Measure and bind results to source

The timing harness copies each warm 32-bit input and runs the compiled sort object. It uses per-thread CPU time on one pinned CPU, a warm-up and 21 rotating, alternating rounds. Ratios are paired within each round. The median of ratios can differ from the ratio of the displayed median times. QEMU rows use eight-byte key and ID records and comparator counts. They are a separate measurement.

The object harness renames external symbols to link variants together and checks the .text section before and after renaming. The indexer extracts each boot payload and verifies both its ELF build ID and executable .text bytes against the matching debug kernel. It also checks the object’s linked bytes and the expected intra-object call relocations. Source locations come from GNU nm and addr2line against those debug files. The Opt-in build resolved 12,856 of 12,909 named text entries. Unresolved entries are omitted. Inline helpers are indexed separately.

The browser counts baseline comparisons using a JavaScript translation of the upstream loop and evaluates the saved tree arrays locally. All 8,285 fresh browser estimates and baseline counts were compared with the saved forest and native measurements. Integer keys and ascending order with default swaps are the supported prediction domain. Reconstructing the baseline is useful for inspection and costs work of its own. This simulator is not intended to run in a kernel hot path.
