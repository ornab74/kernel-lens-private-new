# Learning which cases can share a test result

A narrow research demonstration for previously reported cases. Two compiled invoice renderers supply real layout measurements. The queue, profile assignments, prices of inventory checks, scope policy and arrival order are synthetic. There are no security findings, production binaries, scans or deployments in the experiment.

## Inspect the answer for a specific case

Open `reference/results/first_queue_cases.csv`. It has 10,000 rows. A row with a receipt number has a complete, verified answer to its particular layout question. A row without a number still needs evidence. The labels **changed layout** and **unchanged layout** refer only to the required input amounts.

- Case and branch numbers start at 0. Receipt numbers and arrival steps start at 1. Profile IDs start at 0 within the evaluation catalogue. A confirmation step of 0 means the deployment profile was already known.
- The letters A, B, C and D mean $1,024.87, $17.99, $313.59 and $8,888.88 respectively. Each report requires a complete comparison for every listed amount. No result in the eight arrivals covers D.
- Branch 800 is a useful counterexample. The model favored Open Sans at 22 px. When the eighth record arrived, an inventory lookup established Noto Sans at 22 px. Nine cases could use record 5, which had already arrived. Case 1322 required A and D. It remained open.
- `first_queue.json` lists each incoming record, scope and selected inventory request. `first_queue_audit.csv` is a separate evaluator-only file containing the hidden correct profile and the model's top suggestion. The selection code never reads that file.
- `first_queue_planning.npy` contains soft proposals for each of the eight records using **initial** inventory knowledge. The columns are exported together for retrospective inspection. The online loop sees one incoming column at a time. Entries can round to 0 or 1 even for uncertain cases.
- `first_queue_status.npy` represents the final, verified 10,000 by 8 map. A value of 1 means the complete record is applicable. A value of -1 means that the profile is still unknown and coverage is plausible. Zero means the record is ineligible in the fixture. Neither zero nor -1 establishes anything about software safety.

A short inspection using NumPy follows.

```python
import numpy as np
root = 'reference/results/'
S = np.load(root+'first_queue_planning.npy', allow_pickle=False)
A = np.load(root+'first_queue_status.npy', allow_pickle=False)
print(S[361, [4,7]])  # Scores for records 5 and 8
print(A[361, [4,7]])  # 1, 0 after branch confirmation
print(np.count_nonzero(A == 1))  # 1752 in this example queue
```

## Reproduce it offline from the supplied measurements

The recorded run used Python 3.12.14 on Linux. Dependencies are pinned. Use fresh output paths. Installation may require a package index, then every experiment runs offline.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest -v
.venv/bin/python study.py new-results
.venv/bin/python sensitivity.py new-folds
.venv/bin/python timing.py new-timing.json
```

For a smoke test use `--runs 2` on either study. Full defaults run 64 paired queues per condition in the main evaluation, plus 32 new queues per split in the sensitivity analysis. Replays use one numerical thread. The timings and tiny numerical differences can vary by machine. The tests check the reference observation files, including this particular example branch.

### Regenerate the measurements if desired

On Linux, install a C11 compiler, Fontconfig with `fc-match`, the Cairo 1.x runtime with GNU-style library naming, and the 24 exact font families named by `measure.py`. The local fixture can use public Cairo declarations when headers are absent. The repository includes recorded aggregates so these dependencies are optional for analysis. Font substitutions cause the driver to stop.

```sh
.venv/bin/python measure.py new-measurements
.venv/bin/python study.py local-replay --source new-measurements
```

The C program prints alpha planes for fixed synthetic amounts. The driver compiles widths of 144 and 112 pixels. Output pixels can depend on OS, fonts, Cairo and compiler. Each of 24 families appears at 18, 20, 22 and 24 px. `reference/observations/meta.json` records filenames, digests, version information, split membership and amount lists. These digests identify local files. They do not establish trusted deployment identity.

## What the model actually learns

1. For each of 96 profiles, measure the original renderer on 48 distinct historical amounts. Use 12 to form a reference prototype. The other 36 are a pool of branch observations. No amount used in the four release checks appears in those 48. `original.npy` is 96 by 48 by 17. Measurements include ink width, height, occupied columns, opacity mass, occupied pixels, vertical centroid, spread and normalized ink in ten horizontal strips.
2. The original and revised outputs are compared for the four held-out amounts. `compared.npy` is 96 by 4, in changed pixel counts. The study reads these verdicts only after fitting. The profiles of the records are known when they arrive. Their results cannot affect which branches are checked.
3. The first twelve font families provide training groups. The next six provide temperature calibration. The last six, including Open Sans and DejaVu Sans Mono, are held out for the main evaluation. Their old reference prototypes are available as a catalogue, as they must be for matching. The training and calibration sets never contain the six evaluation font files. All profiles are present in the catalogue. An unknown family outside that catalogue was not modeled.
4. The covariance model learns the directions in which rendering features normally change **within a fixed profile** as invoice amounts change. It subtracts each training profile mean, standardizes using global training spreads and fits a Ledoit-Wolf covariance. The negative squared Mahalanobis distance from each candidate profile prototype is its logit. A smaller spread gives more weight to differences along a stable direction. The simpler distance comparator uses negative standardized Euclidean distance.
5. A separate histogram gradient boosting classifier sees pairs of absolute standardized feature differences. A positive label means the historical branch reading and the catalogue prototype belonged to the same confirmed profile. Every other training profile is a negative. Neither report IDs nor any revised-build outcome are features. Each of 48 training profiles contributes 48 sampled windows per history length, with two history lengths. They are repeated samples from finite observations. The resulting 221,184 pair rows are not independent operating environments.
6. For each model and history length, fit a positive softmax temperature by minimizing negative log likelihood over calibration profiles. This is a ranking score. The temperature can produce very confident mistakes after a change of family. The benchmark reports negative log loss with a 1e-15 lower bound, multiclass Brier score, top-one accuracy and ten-bin top-one calibration error. The uniform comparator has no meaningful preferred class. Its arbitrary ties favor profile zero.
7. The four-fold sensitivity study rotates the blocks of six families. Each block is held out once. The splits share the underlying 24 families. It tests sensitivity to the choice of split, with no claim that these are independent production environments.

## How the 10,000 rows work

The synthetic queue has 1,000 branches. Each starts with one case. The other 9,000 are allocated by lognormal weights. A branch has a single invoice profile. The assigned needs and probabilities are documented in `queue_lab.py`. There are exactly 500 cases whose policy requires a local record. Even identical observations cannot satisfy that requirement. Exactly 300 branches have current manifests at intake. The remaining 700 can only gain one through a simulated lookup.

The release emits eight distinct profile records, one per step out of 24 possible profiles. Four cover ABC, two AB, two A. The order is randomized. Every record covers the same build pair, runtime, comparison rule and policy. All remain valid until step 9. A changed layout is valid evidence on the same terms as an unchanged one. Every step permits 16 branch lookups, all with identical cost and assumed correct answers. There are no implied seconds per step. The study does not model latency, new arrivals, manifest errors, downstream review, a completed repair or release authorization.

For a record j at step t, first screen for exact requested claim, policy, trust, validity and directional inclusion of all required tests. A local-only requirement always fails the screen. Let n(g,j) count the cases at branch g that pass this screen for record j. The score for checking a missing branch is the sum of n(g,j) times the estimated probability that the branch uses j's profile, across the records seen so far. Each branch can have only one profile and each record covers a distinct profile. This disjointness makes the sum valid. Repeated or conflicting records must be reconciled before applying it. Partial evidence from several records is never combined in this demonstration.

The highest scoring unconfirmed branches are checked. Every confirmation is then joined against **all currently valid records**, including earlier ones. The score matrix has no input into the decision function. Unknown profiles remain pending. Recompute the map when a record expires, its scope changes or a conflict appears. A record that satisfies a shared layout check never authorizes action on another requirement.

## Reading the comparisons

- `counts` gives every profile the same probability. It favors branches with many eligible cases under the observed coverage.
- `distance` uses standardized Euclidean distance. `metric` learns the within-profile covariance. `trees` learns a pair classifier. They all have access to the same receipts, options and verification budget.
- `one` uses a single archived observation. `four` uses the mean of four sampled without replacement. In `stale`, 140 of the 700 unconfirmed branches have a different historical profile. Their current verified inventory is unchanged. No such change occurs in the training data.
- `baseline` is what the initially known inventory alone could support after all eight receipts. `eligible` is the result with complete inventory knowledge. `supported` is confirmed after the 128 lookups. `added` is the increase from lookups. `first` and `new_first` report the corresponding initial step. `changed` counts supported comparisons with at least one changed amount. `area` sums supported counts across eight steps.
- `proposed` counts would-be links among initially unknown branches under a 95% top-profile cutoff with all eight records present, before lookups. `unsupported` counts the subset that would join to the wrong current profile. The audit is hypothetical. A wrong profile can give the same layout verdict by coincidence. The audit measures unsupported claims and does not count confirmed real-world errors. A policy with no proposals has no definable precision.
- The intervals in `reference/results/summary.json` resample entire paired queues 4,000 times with fixed profiles, measurements and models. Only queue sampling uncertainty is covered. The main experiment uses seeds 22500 through 22563. Secondary rotations have separate seeds starting at 32600, 33600, 34600 and 35600.
- `timing.py` takes 101 warm samples on the first queue after five warm-ups. Timed work covers 1,000 branch vectors against 24 reference profiles, one 10,000-case count, a 16-branch choice and a verified join. It excludes collection, compilation, training, feature extraction, the lookups themselves, review and repairs. The three timings and their sum are summarized by separate medians.

## Method references

- O. Ledoit and M. Wolf (2004), [A well-conditioned estimator for large-dimensional covariance matrices](https://doi.org/10.1016/S0047-259X(03)00096-4). The estimator is implemented by scikit-learn.
- C. Guo et al. (2017), [On Calibration of Modern Neural Networks](https://proceedings.mlr.press/v70/guo17a.html). The same temperature-scaling technique is applied here to distance and tree scores.
- J. Snell, K. Swersky and R. Zemel (2017), [Prototypical Networks for Few-shot Learning](https://arxiv.org/abs/1703.05175). Conceptual background on comparing examples with class prototypes. This experiment uses measured features and does not train a neural encoder.

## Planning before the records arrive

Run `python3 planning.py` for a separate two-profile decision example. This connects the learned profile scores to the earlier expected-coverage scheduler. It is separate from the benchmark, where arrivals are supplied by the experiment and only inventory requests are chosen.

Maintain a separate residual for each case and profile. Initialize it to waiting cost times the profile's score. For a pending test multiply only that test's profile entry by the probability of failing to answer, leaving the other possible profiles untouched. A new test's marginal value is its success probability times the sum of the corresponding residuals for cases it can cover. Conditions include mutually exclusive profiles, independent completions conditional on those profiles, and individually sufficient answers. Do not combine a set of jointly required partial results this way.

Two tests can both have marginal applicability of 50%. If both require the same profile and always finish, their combined coverage is 50%. If they require opposite profiles, the combined coverage is 100%. Treating applicability as independent yields 75% in both cases. The unit tests enumerate the outcomes of four proposed tests, three cases and two branches to check the more general calculation. No forecast updates any verified status.
