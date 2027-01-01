# A second prospective test of transfer across Linux builds

This extension has its own population, forecast lock, reference inputs
and score. Nothing here changes the [first study](../unseen/PLAN.md).
The following plan precedes evaluation of any candidate in either study.

## Why add another release?

Two adjacent releases give a weak test of code drift. Linux 6.12.100 is
23 patch levels earlier than the original measurement base. This is a
backward transfer test in the same 6.12 family. An extrapolation to future
releases, other architectures or production traffic would go further
than this design allows.

The source archive is pinned to its published SHA-256. Start from the
6.12.123 configuration and run `make ARCH=x86_64 olddefconfig`. Keep the
[resulting configuration](linux-6.12.100.config). Old options, architecture
capabilities, compiler flags and the free region test differ between these
releases. Always use the reference compiled from the **same** release.

## What the learner may see

1. Freeze the original point forecasts and complete their evaluation on
   6.12.123 and 6.12.122. Keep the original model and all results intact.
   The new fit may proceed even if the original performance gate fails.
   An incomplete or invalid source record cannot enter this fit.
2. For 6.12.100 use one stock function-entry profile and three stock
   measurement guests per suite for reference adaptation. They are a
   fixed setup cost of 16 boots. Never use these observations as evaluation
   controls. Use the stock KUnit inventory to check exactly which tests
   belong to this release.
3. The updated model may use verified observations from the first study
   as training data. Its hyperparameters must be selected with all
   appearances of each held-out recipe across releases kept out of its
   training fold. Do not use time stamps, image hashes, trial order or
   post-change profiles as numerical predictors.
4. Seal the new images and publish point predictions, learner code,
   analysis code, setup inputs and parameter choices before collecting
   evaluation guests. Raw validation data from 6.12.100 must never be
   opened during the fit. Keep the original forecasts as a comparison.

## Allocation

Use all six reporting combinations from the first study. Cross them with
four new bundles of memory or mapping edits. One uses `smaps` and `batch`
together, one uses `filemap` and `vmlookup` together, one combines `smaps`
with both file related edits, and the fourth includes all four. These
**24 recipes** never occur in the first study or its training set.
Also compile six recipes repeated from the first study to distinguish
transfer of known combinations from transfer to new compositions.
See [design.py](design.py) for the full allocation.

For the standard suite, collect three cycles with one reference shared
by three candidates. Keep the new recipes in separate blocks from the
six repeated anchors. Order all groups, subjects and controls by the
registered hashes. This gives 120 guests including 30 references.
Use the six new recipes in `EXTRA` for each of the three additional
suites. Three cycles with the same control ratio give 72 more guests.
Measure every workload in each selected guest with the original counter,
clock, runtime and network isolation. Include the control interval only
in validation. Use every valid slot once. Preserve failed attempts.
Run KUnit and a two-CPU contract guest for each of the 31 images.

## Analysis

The primary outcome of this extension is equal-weight mean absolute
error in suite kernel instruction percentage points on the **72 new
standard comparisons**. Use the same ratio of sums as the first study.
Report the other 18 standard comparisons and each additional suite
separately. Compare the updated model to the original field forecast
transferred unchanged, a version using only 6.12.100 reference adaptation,
and the original zero, median, nearest, standalone sum and joint controls.
Also show per-job error, tails, worst cases and directional mistakes.

Use 10,000 paired, cycle-stratified resamples of the 24 primary blocks.
Keep all three candidates of a selected block together. Calculate the
change in MAE against the frozen original forecast, including its two-sided
95% percentile interval. Also report gains against each alternative and
the sensitivity to removing each cycle and each new memory bundle.
These intervals describe repetition within this small design.

For a positive statement about **learning from measured changes**, require
lower primary MAE than both the original and the reference-only forecast
with a strictly positive lower interval endpoint against the original.
Separately check the first study's absolute error, tail, control and
external suite targets. Report every miss, including a failure to improve
over the original. There is no authorization for automatic deployment.
An unchanged model, an unfavorable comparison or a withheld decision
remains a result of the experiment.
