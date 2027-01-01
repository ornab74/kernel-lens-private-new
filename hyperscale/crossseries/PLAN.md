# Can one measured build teach us about twelve others?

The [forward test](../forward/PLAN.md) completes a grid of editing
choices within Linux 6.12. Here the **kernel series changes**. The
editing choices have been seen before. The compiled images, unmodified
reference and operating system release are new.

This registration precedes reading the scores of the 6.12 experiments.
It leaves their predictions, gates, offline reader and monitoring exercise
unchanged. These are conditional engineering tests on one x86-64 host.

## Why Linux 6.14.11?

We checked source compatibility against upstream archive digests before
selecting a target. All seven existing performance patches apply without
fuzz on 6.13.12 and 6.14.11. Three require changes on 6.18.71. We chose
the more distant of the two compatible releases. This is a deliberately
selected historical transfer test. We did not sample a random distribution
of kernels, and release numbers do not imply a chronology of publication.

Start from the original configuration, update the version and run
`make ARCH=x86_64 olddefconfig`. Save the result, publish all executable
identities and use the same unmodified emulator and guest images. Do
not install a new kernel on the host.

## Allocation

Cross the six reporting choices with two memory combinations, `sf` and
`sfv`. The latter includes the same two edits plus `vmlookup`. This
gives twelve targets in a balanced factorial design. Their common
components make them correlated observations. Use `mib-pair-bv` as a
separate calibration candidate. This exercises reporting and memory
edits in a different combination. It cannot be an evaluation subject.
See the [fixed allocation](design.py).

1. Build the fourteen images including an unmodified reference. Check
   the return to the reference. Seal all images before any boots. Publish
   the source archive and exact boot image deltas.
2. On the unmodified reference only, collect one function profile and
   three measurement guests per suite, plus one KUnit and one two-vCPU
   audit. These two audits count once in the quality totals. The
   `/proc` schema can legitimately change across series. Bind the
   schema digest, KUnit inventory and additional audit schema to the
   new stock kernel. Require agreement with all prior application
   checks, guest identities and marker checks. Preserve the list of any
   changed schema digests and test inventory differences.
3. Replay all three earlier studies, including failures. Train on their
   698 verified comparisons. The primary estimator must see **no**
   6.14.11 candidate outcomes. Publish cold forecasts and code in Git
   for all thirteen changes and four suites before the calibration run.
4. Measure only the calibration candidate, once per suite, each with a
   fresh control. Update predictions for the remaining twelve. Publish
   this separate lock before any evaluation or quality guest on a target.
5. Run all twelve targets on **every** suite in three cycles, three
   candidates per fresh control, in the deterministic order in the
   allocation. This yields 48 control blocks, 192 guests, 144 comparisons
   and 2,352 job intervals after excluding the tiny control job. Run
   the same two correctness checks on every changed image. Including
   setup, calibration and all 28 quality guests, this test requires
   244 accepted guests.
6. Keep full transcripts, counters and failed attempts. Admit no
   duplicates or extra slots. A missing or invalid observation prevents
   scoring. Preserve failures and the reason for any recovery. Resume
   missing slots only. Any rejected attempt disqualifies the study
   from a shadow recommendation.

## Estimators and analysis

The [mathematical specification](METHODS.md) fixes the cold fit and
one-build update. The primary endpoint is cold **mean absolute error
in percentage points** of paired suite instruction change, averaged
equally over the four suites. Report it against the forward learner
retrained with the same 698 pairs. Additional baselines include the
original field with the new stock profile, the frozen forward learner
using that profile, historical median, standalone sum and zero change.
Record the cold error on the calibration example separately.

The secondary question is whether seeing the one calibration candidate
improves on both the cold forecasts and simply copying its residual
to all twelve other candidates. Use the same endpoint on exactly the
same evaluation rows. No choice of method can depend on those outcomes.

Report each suite, repeated-cell means, signed bias, tails, errors
per job for the cold and updated forecasts, and maximum error. Report
sensitivity to deleting each cycle, suite, reporting choice or memory
combination. For gains over the controls draw 10,000 paired resamples,
sampling four whole blocks with replacement within each suite and cycle.
Report ranks 250 and 9,750. These are conditional intervals on fixed
workloads and one calibration result. They omit machine, release,
training and calibration uncertainty.

For a substantial gain require at least 10% lower primary error than
the retrained forward model and a positive lower interval endpoint.
For evidence supporting the one-build update require a positive lower
endpoint against **both** cold and copied-residual forecasts. Treat these
as separate questions. For either model also report every miss against
the previous absolute engineering thresholds, standard MAE at most
0.20 points, standard 95th percentile at most 0.50, and each additional
suite at most 0.50 and better than zero change. These criteria authorize
no deployment, regardless of outcome. Keep this new registry separate
from the released 6.12 reader.
