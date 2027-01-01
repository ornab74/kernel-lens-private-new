# A prospective test on the next Linux stable release

The first two designs leave a finite, precisely identifiable population
unmeasured. Can an estimator trained on those experiments predict the
remaining combinations on a **newer** Linux release? This question is
registered separately while measurement of the first experiment is
underway. The analysis uses no first-study evaluation outcomes at the
time of registration. It changes neither previous experiment nor its
eligibility rules.

## Population

Use Linux 6.12.124, one patch release newer than the original training
kernel. Verify the upstream archive SHA-256, all source edits, build and
module identities. The normalized x86-64 configuration equals that of
6.12.123 after changing the version comment. Use the same verified
emulator, guest runtimes, workload contracts and counter as before.

Six reporting choices (two counter implementations times three formatter
choices) and the sixteen subsets of four memory edits give 96 distinct
sets. Their partition is determined solely by edit membership.

| Population | Distinct combinations |
|---|---:|
| Historical training including the unmodified reference | 10 |
| First study, shared across 6.12.123 and 6.12.122 | 24 |
| New combinations first tested on 6.12.100 | 24 |
| Remaining combinations first tested on 6.12.124 | 38 |

Thus coverage of the complete grid spans **several releases**. It would
be incorrect to claim 96 builds per release or 96 independent inventions.
The same seven reviewed performance changes appear repeatedly.

## Allocation and blinding

1. Use the [published assignment](design.py). Compile all 38 remaining
   combinations and a clean reference. Seal their hashes before booting.
   Reuse no candidate executable text from any previous population.
2. For each of the four suites, reserve a stock-only function profile
   and three stock measurements to set reference exposures and counts.
   Also establish the stock KUnit inventory. Evaluation controls are
   collected later and cannot be drawn from these setup guests.
3. Replay both previous experiments completely before learning. Their
   measured data may enter the fit even if their error targets failed.
   An invalid measurement cannot enter it. Freeze code, hyperparameters,
   predictions for every suite and job, diagnostic bands, the allocation
   and all inputs in Git before any evaluation or candidate quality boot
   of this cohort. Never select a model using a 6.12.124 candidate label.
4. For the 35 standard jobs, use four cycles. In each cycle divide the
   20 changes with at most one memory edit into five blocks of four, and
   the 18 changes with three memory edits into six blocks of three.
   Randomize deterministically within each stratum, then across blocks
   and within the block including its own reference. This yields 196
   separate guests, including 44 controls.
5. Run the six fixed recipes in `EXTRA` on the application, exporter
   and PostgreSQL suites. They span the six reporting choices and both
   memory strata. Use three cycles and two blocks of three candidates
   plus a control per cycle and suite. This adds 72 guests including 18
   controls. Count every valid slot once. A missing slot blocks scoring.
   Retain failed attempts and withhold eligibility if there are any.
6. Run KUnit and a two-vCPU contract check on all 39 builds. Count the
   clean inventory once. This gives 78 quality guests in all.

## Learning from previous measurements

The new learner can now see modified-build data on **all four suites**.
Use 330 previous standard comparisons, including the repeated anchors,
and 54 for each additional suite, giving 492 comparisons. Do not treat
these as 492 independent controls. Use the 6.12.123 reference on the
first two releases, and each adaptation release's own reference on
6.12.100 and 6.12.124. Neither release number, image identity, candidate
traces, completion order nor candidate timing is a quantitative input.

For each suite, fit the residual percentage change of each job relative
to a prior prediction. Include two possible priors, the original event
model and zero. Use the seven edit indicators and the two registered
formatter and network product terms. Within a block with a shared
reference use the inverse of the working covariance `I + 11ᵀ`. This
approximates equal, independent guest noise before control subtraction.
Use ridge weights 1 on individual terms and 4 on products. Consider
penalties of 0.125, 0.5, 2, 8, 32 and 128, plus each unadjusted prior.
There is no intercept. Sum job predictions using reference instruction
weights. The [technical note](METHODS.md) specifies the calculations.

Hold out a **whole subset of memory edits** across all reporting choices
and releases. Remove every training row sharing a control with a held-out
row. Repeat for each of the eight previously measured subsets. Evaluate
suite absolute error, weighting subsets equally. For each possible
deletion of one subset score, select the minimum on the remaining scores.
Break rounded ties by favoring the field prior and then stronger
regularization. Average the eight selected predictors after refitting on
all source data. Use this procedure for each suite separately. Retain
all validation scores and votes. Also run it with each prior alone and
with diagonal working covariance as ablations.

For an error diagnostic, repeat the entire residual selection and fit
with one previous release's evaluation rows excluded. Keep the original
6.12.123 historical and calibration fit fixed throughout. Evaluate the
omitted comparisons as a unit. Within each
suite retain the maximum absolute error per control block, and take the
order statistic at the ceiling of 0.9 times one plus the number of blocks,
capped at the maximum. Evaluate both individual and all-members block
coverage, width, abstention and incorrect direction on the forward test.
This diagnostic offers no distribution-free coverage guarantee.

## Outcomes and decisions

Use the same paired ratio of sums as the first study. **Primary loss**
is the arithmetic mean of four suite MAEs, with equal weight per
comparison within a suite. This makes a difficult application suite
visible even if the standard suite receives more replication. Report
per-suite errors, bias, 95th percentile, worst error, errors on means of
repetitions, job errors, direction and results for each memory stratum.

Compare against zero, historical median, nearest, standalone sum, joint,
exposure and the original field. Also include the original field and
the previous learned multipliers applied to fresh 6.12.124 reference
measurements. The zero-prior learner tests how much is gained from field
information when all methods have access to the same new measurements.

Use 10,000 paired resamples of entire control blocks, with replacement,
within suite, cycle and standard memory stratum. Preserve the original
suite weights. Report equal-tailed 95% percentile intervals for gains,
positive if the new model is better. Report sensitivity to omitting each
suite and each reporting choice. Treat these as conditional estimates
on a fixed, small design. No independent hardware replication is implied.

For evidence of a substantial gain, require at least 10% lower primary
loss than **both** the reprofiled original and reprofiled previous update
and a strictly positive lower interval endpoint against each. To attribute
a gain to the field prior, separately require a positive lower endpoint
against the zero-prior learner. Show unchanged or worse performance
explicitly. For eligibility additionally require complete validation,
standard MAE at most 0.20 points and 95th percentile at most 0.50 points,
standard MAE at least 10% below the standalone sum with a positive lower
endpoint, and each additional suite's MAE at most 0.50 points and below
zero change. Keep results separate from both previous gates.

Even passing all targets supports only a laboratory shadow evaluation.
Nothing here tests native latency, energy, live service rollback, updated
workload traffic or deployment to another machine.
