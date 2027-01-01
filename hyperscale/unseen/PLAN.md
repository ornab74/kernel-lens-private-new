# Prospective Linux workload transfer study

This plan precedes measurement of the new candidate images. [The assignment
code](design.py) is part of the plan. A second, machine-readable lock will
freeze the fitted parameters, predictions, input hashes and scoring code
before the first candidate measurement. Changes to the analysis after that
point must be separately identified.

## Question and population

Can measured effects on older builds predict the cost of a previously
unmeasured combination of edits? The target is a **new compiled image**.
The previous [repeat-run experiment](../linux_field/README.md) required
seven historical groups for the exact candidate. It cannot supply a cold
forecast. This study requires no candidate run, counters or profile at
forecast time.

The primary population is the entire grid below. Each cell combines known
edits in a new way. The two source releases are consecutive patch releases
in the same stable series. This design tests composition and a small shift
in release. Claims about arbitrary edits, different configurations,
architectures, native speed, energy or latency require different experiments.

| Factor | Levels |
|---|---|
| Linux source | 6.12.123 and 6.12.122 with the same x86-64 configuration options |
| Protocol counter reporting | Stock or `mib` |
| Decimal formatting | Stock, `digits` or `pairwrite` |
| First additional edit | `smaps` or `batch` |
| Second additional edit | `filemap` or `vmlookup` |

There are 24 candidates and one freshly built reference per release.
The reference has no performance edits. Compile the kernel and modules
from the pinned source archives, apply only the registered project patches,
and compare the compressed image with the just-linked ELF. Reject duplicate
candidate text sections, including any match to a historical build. Each
image stays in an isolated lab. No host installation or deployment is planned.

## Allocation and controls

- Use historical standard workload measurements of `base`, the seven
  individual edits and the two reporting combinations `stack` and
  `reportpair`. Add six cycles of the nine historical changes in permuted
  groups of three, each with its own control. These 72 calibration guests
  are training data only. The other three suites supply historical reference
  profiles and reference counts only. Exclude their modified-build results
  from fitting.
- Run all 24 candidates on all 35 standard workloads in five cycles per
  release. In each cycle permute the candidate list, group four candidates
  with one shared control, then permute all five positions. Use a fresh
  guest for every slot. This gives 300 guests, including 60 controls.
- Test transfer to 14 additional jobs in three suites. The application
  suite covers an external module build, Git repacking, two I/O interfaces,
  two HTTP modes and thread scheduling. The other suites exercise three
  Node Exporter modes and four PostgreSQL 17 operations. Use the six fixed
  cells in `EXTERNAL`, one for each reporting combination. Run three cycles
  with one control per three candidates in each suite and release, for 144
  additional guests including 36 controls.
- The plan totals 444 evaluation guests, 348 candidate runs and 96
  controls. Counting only jobs after the control interval, it yields 11,172
  measured intervals including the reference runs. A workload occurring in
  multiple runs does not become a new independent application.
- The deterministic SHA-256 ordering in `design.py` controls assignment,
  independent of completion times. Workers may overlap. Run the original
  one-vCPU QEMU TCG harness with network interfaces disabled, a fresh
  snapshot, the same clock and runtime identities. Include `noop` for
  validation only. Do not truncate the workload mix or discard an outlier.
- Check a trial's image, release, QEMU binary, firmware, guest inputs,
  fixed output contracts, serial log, intervals and counter values. Archive
  these records losslessly. Missing slots, duplicates or a failed output
  check block a complete score. A failed infrastructure attempt may be
  retried in the same slot with a recorded explanation. Keep its available
  evidence. Never replace a valid slot.

## Estimands and interpretation

For a candidate and its assigned reference, let $T_j$ and $B_j$ denote
kernel instructions during job $j$. Forecast the suite percentage change
before observing either guest in that block.

$$
y = 100\left(\frac{\sum_j T_j}{\sum_j B_j}-1\right).
$$

The primary endpoint is mean absolute error in percentage points across
the 240 standard candidate runs. Every release, cell and cycle receives
equal weight. Also report errors of five-cycle means per cell, per-release
results, tail errors, per-workload errors and errors on the external panels.
Report the external suites separately. The sum of the 35 workload
percentages is not a suite percentage.

Compare the frozen model with zero change, the median historical change
across the nine training edits, the nearest historical recipe and the
sum of standalone effects. The key stronger comparator is the **standalone
sum**. Give it the same training counts. Also report ablations for exposure
weighting and interactions. A model using one revealed target measurement
would be a separate experiment.

Keep all the candidate errors for a shared control together when resampling
blocks. Report sensitivity to deleting one cycle, one release and one
composition. A resampling interval describes repeatability on this grid.
The subjects share code, guests and workloads. Hundreds of runs cannot
establish independence across the Linux ecosystem.

## Decision rule for shadow operation

These are engineering targets chosen for this study. They are not service
level requirements supplied by an operator.

1. Verify every scheduled result, source identity, prediction lock and
   contract. Check the new images with the project's kernel unit and
   two-CPU contract tests. Publish failed checks with the successes.
2. Require at least a 10% relative reduction of primary error against the
   standalone sum, improvement in each release, and a positive lower
   endpoint of a two-sided 95% block resampling interval for the gain.
3. Require standard mean absolute error at most 0.20 percentage points
   and 95th percentile error at most 0.50 points. Require each external
   panel's mean error at most 0.50 points and below zero-change error.
4. Fail closed outside the approved build and workload scope. Keep
   measurement mandatory for acceptance. Treat a failed target as a reason
   to withhold a recommendation. A post-hoc revision may qualify only in
   a new prospective test.

Even a pass only supports a **shadow evaluation** in this lab. Production
rollout additionally needs a representative deployment environment, operator
budgets and acceptance criteria, independent replication and recorded
rollback and monitoring experience. No numerical rating can substitute
for those observations.
