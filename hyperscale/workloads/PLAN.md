# Can a field predict an unfamiliar job on an unfamiliar kernel?

The first four prospective studies share a set of 49 jobs. A good fit
there could learn the names and sensitivities of those particular jobs.
This additional experiment withholds both a kernel series and eight
whole workload definitions. We register it before reading any candidate
performance outcomes from the earlier studies. It changes none of their
estimators, assessments, comparison sets or gates.

## What changes

Use signed upstream Linux 6.13.12. This is the other compatible series
identified during the [6.14 selection](../crossseries/PLAN.md). The
architecture, compiler environment, library packages, emulation, seven
performance edits and workload harness come from the earlier lab. This
is a targeted distribution shift within that system. Some of the same
programs and editing combinations occur in the earlier data.

Build a clean image and cross the six reporting choices with two pairs
of memory edits, `sf` and `bv`. Keep the full kernel, module and source
checks. No candidate may repeat a previous executable section. Seal the
13 identities and check the return to stock. Publish the upstream archive
and the lossless deltas. As in the other studies, execute restored images
only in disposable QEMU guests without an external network.

Run four application workflows on fixed inputs. Each has a second mode
that also collects process mapping, TCP/IP and protocol statistics from
the guest. This deliberately varies how much of the affected kernel code
is exercised. The collection frequency is an experimental variable. It
does not represent measured customer traffic.

| Workflow | Required operation |
|---|---|
| Git | Bundle a repository and validate a fresh copy |
| SQLite | Back up a populated database and check the recovered records |
| Redis | Apply a sequence of transactions to a ledger and verify balances |
| Data processing | Stream records through compression and verify the recovered data |

Use the [fixed job order and allocation](design.py). Alternate which
mode goes first across the four workflows. This reduces one systematic
order effect but leaves possible within-guest carryover. Require matching
application contracts, clean exits and marker checks in all slots.

## What the model can see

On the unmodified 6.13.12 reference, collect one function profile, three
measurements, KUnit and a two-vCPU correctness audit. Retain the reference
inventories and require the changed images to agree. The first four
guests are setup. The last two count once as correctness checks. Verify
the guest file identities, raw counters and serial logs. The new jobs
and their profile are absent from all earlier model fits.

After the four previous experiments have been scored and replayed, learn
from their **842** verified candidate comparisons. Use the source job's
reference exposures and instruction weight, edit membership and the
historical event rates. The transfer estimator must work without an
intercept keyed to a job, kernel or image. The [methods](METHODS.md)
specify the model family, cross-validation, averaging and controls.
Record the entire fit, all comparison forecasts, inputs and source code
hashes before booting any changed 6.13.12 image. Bootstrap, sensitivity
and scoring code are also included in this lock.

Collect five cycles of all 12 changed images. In each cycle form four
blocks of three candidates with a new shared control. There are 80
evaluation guests, 60 comparisons and 640 application intervals. The
480 paired job changes share controls, kernel code and inputs. Complete
KUnit and the same two-vCPU correctness audit for every change. Overall
this extension needs 110 accepted guests. Preserve rejected attempts and
any available raw files, then resume missing slots only. A missing slot,
failed check or changed digest prevents a complete replay. Any rejected
attempt withholds eligibility even if a rerun succeeds.

## Estimands and criteria

For job $j$, measure the percentage change in guest kernel instructions
from its own assigned reference. For the suite use the ratio of sums.
The **primary loss** is the mean of the absolute job errors, equally
weighted across eight jobs, twelve images and five cycles. It prevents
offsetting mistakes between jobs from disappearing inside a total. The
secondary loss is the mean absolute suite error over 60 comparisons.
Use percentage points throughout. Report bias, upper tail, worst error,
per-job and per-mode errors, and sensitivity to dropping each workflow,
cycle or memory combination. Show same-cycle reference dispersion.

For each gain resample four whole blocks with replacement per cycle,
10,000 paired draws, preserving all eight jobs and every sibling of
each shared control. Report the 2.5 and 97.5 percentiles. These intervals
condition on the training data, stock runs, selected applications, code,
emulation and one host. They do not estimate variability across possible
kernel distributions.

To claim a substantial advance in unfamiliar-job prediction, require at
least 10% lower primary error than the original reprofiled field and a
strictly positive lower endpoint against both that field and zero change.
For a laboratory shadow recommendation also require all validation
checks, suite error below zero change, suite MAE at most 0.20 points and
95th percentile at most 0.50 points. Publish all misses. Predictions
cannot authorize production use, skip acceptance tests, or support a
claim about native throughput or latency.
