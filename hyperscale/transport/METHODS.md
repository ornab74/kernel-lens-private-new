# What the model learns from a completed batch

The first experiment treats 48 new binaries as test data. Once their
forecasts and observations have been scored and preserved, the next
experiment can learn from those results. Its test subjects must be
different. This is the point of the [second release design](PLAN.md).

## Two kinds of information

Suppose an edit saves instructions per call in two kernels. On a third
kernel, the same workload may enter the function more often. The edit
may also have a different cost per call. A prediction can improve
through a better count, a better cost estimate or both.

We separate these with three forecasts for each new build.

| Forecast | Event rates | Reference profiles and workload counts |
|---|---|---|
| `field` | Frozen original | Historical 6.12.123 |
| `reprofiled` | Frozen original | Stock 6.12.100 |
| `updated` | Rates corrected using first-study outcomes | Stock 6.12.100 |

The last two share the exact same new reference evidence. Only their
difference measures the incremental predictive value of the update
conditional on this reference. The three application suites contribute
no modified-build outcomes to fitting. A job-specific correction is
available only for one of the 35 standard workloads.

The target reference requires four profiling runs and twelve separate
measurement runs. This is an up-front cost shared across candidate
forecasts. Every candidate is still measured for the experiment.

## Partial pooling

Let $X_{ijc}$ denote the original prediction for channel $c$ on build
$i$, job $j$, expressed as a percentage of reference job instructions.
It includes the channel’s fitted rate, exposure and edit activation.
Let $y_{ij}$ be the measured job percentage and let
$r_{ij}=y_{ij}-\sum_c X_{ijc}$. The correction estimates one vector
$u$ shared by all jobs and one vector $v_j$ specific to each job.

$$
\hat y_{ij}=\sum_c X_{ijc}(1+u_c+v_{jc}).
$$

A channel absent from the original prediction remains absent. For
a job outside the standard training suite, set $v_j=0$. For the new
release, recompute the exposure counts and reference denominator
before multiplying by the learned corrections.

For each training fold, estimate the job variance from repeated
observations within each release and edit recipe. A floor of 0.05
percentage points on the standard deviation limits the influence of
a nearly noiseless job. Let $W_j$ be the inverse variance times the
identity matrix. For a vector $a$, write $\|a\|_W^2=a^TWa$.

$$
\min_{u,v}\ \sum_j
\|r_j-X_j(u+v_j)\|_{W_j}^2
+\frac{\|u\|^2}{s^2}
+\sum_j\frac{\|v_j\|^2}{t^2}.
$$

Larger $s$ allows greater shared changes. Larger $t$ lets individual
jobs depart further from the shared estimate. A zero value fixes
the corresponding correction exactly at zero and avoids division.
The zero-zero candidate reproduces the original estimates. These
are predictive penalties. Correlation within control blocks precludes
reading the normal equations as an independent-sample likelihood.

## Solving and checking the update

Let $G_j=X_j^TW_jX_j$, $h_j=X_j^TW_jr_j$ and $E_j=(I+t^2G_j)^{-1}$.
Eliminating the local coefficients leaves a 14-dimensional solve.

$$
\left(s^{-2}I+\sum_j E_jG_j\right)u=\sum_j E_j h_j.
$$

$$
v_j=t^2E_j(h_j-G_ju).
$$

This is a Schur complement of the joint normal system. For positive
penalty widths the regularized system has a unique solution. The
implementation bounds each final multiplier to the interval $[0,2]$
and rounds it to eight decimal places. A channel can be suppressed
or doubled. A sign reversal requires a different model.

An independent computation uses a QR reduction of each job’s observations
and response, constructs the full augmented least-squares problem,
and solves the active columns by singular value decomposition. It repeats
every validation fit, checks the selected penalty widths and reconstructs
predictions from the raw reference trace tables. The second implementation
also reopens the guest counters and recomputes the main bootstrap interval.
Both implementations use the same experiment definitions and raw measurements.
Agreement checks the numerical work. Independent data collection would
require a separate replication.

## Choosing the penalties without sharing a test control

The grid for each width is $\{0,0.02,0.1,0.5\}$. For each of 24 old
recipes, withhold all ten of its measurements across both releases. Also
remove the 30 other observations that used the same ten controls. That
leaves 200 training pairs per fold. Compute the noise weights again using
only those 200 observations. A procedure that removed just the ten target
rows could still learn from the noise in their shared denominators.

Choose the width pair with the smallest mean absolute suite error over
all 240 held-out predictions, breaking rounded ties in registered grid
order. This evaluates 384 fits. The same 240 responses select the
penalties, so the minimum validation error is not an unbiased estimate
of the selected model’s future error. Refit the chosen model once on
all 240 comparisons, freeze the predictions for Linux 6.12.100, and
evaluate the separate real guests.

## What could still fail?

The first grid always includes exactly one of two edits from each memory
factor. Its observations cannot directly reveal what happens when both
members of a factor are present. The second grid tests this assumption.
Only the 24 new recipes enter the primary score. The six repeated
recipes help distinguish a change of release from a change of composition.
Changing the release can also change the configuration, compiler behavior
and available paths. These experiments cannot independently identify all
of those mechanisms.

Progress on a repeated recipe or one application does not establish a
general improvement. The [decision rule](PLAN.md#analysis) compares the
update to both prior field forecasts on the new recipes and reports the
paired interval. A finding can be useful even when that criterion fails.
