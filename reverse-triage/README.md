# Running the inference surface backward

This small research implementation asks which authorized records would help the largest number of waiting decisions. All cases, record sources, time slots, assignments and outcomes are synthetic. The code has no network client, production interface, scanner, patcher or deployment function.

**A routed case has a justified next step.** A conclusive result sends it to its repair owner or to a reviewer who must reconcile the build record. Each case still requires any applicable security review, remediation and independent verification. The experiment assumes a trusted eligibility map. It measures no rate of erroneous real-world approvals.

## Reproduce the study

The recorded run used Python 3.12.14 on Linux. Dependencies are pinned in `requirements.txt`. Once installed, the experiment runs offline. In the extracted directory, run the following commands. Choose new result directories each time.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest -v
.venv/bin/python exact.py
.venv/bin/python transfer.py
.venv/bin/python study.py new-primary --timing
.venv/bin/python adaptation.py new-holdout
.venv/bin/python flow.py new-flow
```

If these packages are already present, use your existing Python interpreter. Omit `--timing` to skip the million-case timing check. Use `--runs 2` for a quick smoke test. The recorded estimates use 64 paired queues per experiment and a single numerical thread. The timing file necessarily varies. Small numerical or tie-breaking differences may occur on other platforms.

## What is in the package

| File | Purpose |
| --- | --- |
| `scheduler.py` | Sparse transpose calculation, batch selection, oldest-case baseline and verified updates |
| `exact.py` | Exact finite-world decision risk with correlated observations and an example of complementary facts |
| `fixture.py` | Synthetic queue, record generator, training, recalibration and simulated clock |
| `study.py` | Main comparisons, stress tests, calibration, paired bootstrap and CPU measurement |
| `adaptation.py` | Independent evaluation of a mixture that reacts to the results actually seen |
| `transfer.py` | Bayesian update for related release families and an exact invoice layout example |
| `flow.py` | Timed arrivals, reuse of earlier evidence and a capacity limit on accepting handoffs |
| `test_study.py` | Eighteen tests, including exhaustive expected value, finite differences, no look-ahead and missing evidence |
| `reference/replays.csv` | One row per queue, scenario and policy, with cumulative counts at each minute |
| `reference/summary.json` | Mean endpoints, uncertainty intervals and paired differences |
| `reference/calibration.json` | Brier scores, logarithmic loss and ten-bin reliability summaries |
| `reference/example.json` | First queue, including request IDs, scores and returned evidence by round |
| `reference/parameters.json` | Run parameters and library versions |
| `reference/timing.json` | All local CPU samples. Columns are scoring, planning and total milliseconds |
| `reference/holdout/` | Per-round counts, expert weights and aggregate results from 64 new queue seeds |
| `reference/transfer.json` | Exact probabilities and expected losses for the separate invoice example |
| `reference/flow/` | Timed intake results and per-minute queue accounting for 64 additional seeds |

## How a round works

Each row of the sparse matrix A is a distinct, previously reported case and deployment decision. Each column is a request for an existing record. An entry of one means that a verified answer from the column suffices for this row. The learning system cannot add edges. In a real implementation, match the exact claim and scope including the artifact, configuration, workload, test version, policy and validity window. A deployment-specific requirement cannot be borrowed from a peer.

For pending records P due in this round and requests S already selected, the remaining expected waiting cost is

    residual[i] = waiting_cost[i] × product(1 − A[i,k] × p[k] for k in P ∪ S)
    gain[j]     = p[j] × sum(A[i,j] × residual[i] for all cases i)

This is one sparse transpose multiply and an elementwise product. Add the largest positive gain, reduce only the residuals for linked cases, and repeat until slots run out. Both formulas assume sufficient alternatives and independent outcomes conditional on history. They do not apply to requirements that must be met together. The exact calculator illustrates that limit.

The probabilities are for a **usable record by the end of a time slot**. They are never estimates of the safety of a patch. The queue changes only after the selected and already pending jobs return. A single conclusive result applies to all and only its linked waiting cases. An inconclusive result leaves those cases open. The primary experiment has no erroneous authoritative records, inventory drift within a run, concurrent new arrivals, repeat retries of the same job, or downstream review capacity limit. A separate test introduces timed intake and limited handoff capacity.

## Experimental design

- A queue contains 10,000 waiting cases of equal weight, after deduplication and outside the emergency lane. There are 500 evidence groups. Each group receives at least one case and the rest follow lognormal sampling weights. Exactly 500 cases have no certified links and stay open.
- Each group has three optional records. The first covers all linked cases in the group. The other two cover random subsets with probabilities 0.82 and 0.58. A parallel repair emits one additional possible record in each of 30 randomly chosen groups. All sources in a group agree when conclusive. A group-level random assignment sends about two thirds of the cases to a repair owner and the rest to record reconciliation.
- One minute has 16 optional requests and 2 records from the ongoing repair. We simulate 15 minutes. The repair itself is represented only by its timed evidence stream. The simulator never builds or evaluates a security patch. Every policy receives the same maximum worker budget and potential outcomes for a queue. All main comparisons use 240 optional jobs. Some smaller graphs run out of useful requests earlier.
- The first training seed is 2081 for 50,000 rows. Seed 2082 supplies 12,000 rows for calibration. The 64 main seeds start at 34000. The 64 new evaluation seeds for adaptation start at 74000. The probability generator in `fixture.py` is deliberately nonlinear. It was designed to make record quality predictable. Both predictors use pre-request metadata. The calibration fit maps predicted log odds to a probability on held-out data.
- The logistic model uses standardized features. The histogram gradient boosting classifier has 100 iterations, up to 15 leaves, learning rate 0.09 and L2 penalty 1. The main evaluation includes all 97,920 possible records across queues, including unrequested records whose outcomes are known only to the simulator. A production log would have selection bias. Collect a separate audit sample where policy permits, record selection probabilities and evaluate on later time periods and held-out source families.
- The reported 95% intervals use 4,000 paired bootstrap resamples of queues. Each comparison keeps the same map and potential outcomes within a pair. The fitted models remain fixed. This describes sampling variation within a designed simulator. It provides no estimate of the production effect or additional uncertainty from retraining.

## Reading the controls

| Policy | Choice of next records |
| --- | --- |
| `fifo` | Oldest eligible case nominates an available source in a fixed random order. All policies reuse returned records. |
| `flat` | Greedy expected coverage with one training-set success rate for all records |
| `linear` | Same planning rule with recalibrated logistic regression |
| `trees` | Same planning rule with recalibrated boosted trees |
| `independent` | One ranking by learned expected yield. Ignores overlap within a batch and with pending results. |
| `unplanned` | Accounts for overlap within the batch but ignores the pending evidence when selecting work. Still receives the repair evidence. |
| `no_stream` | Uses the tree policy with all 30 records from the repair withheld |
| `true_rate` | Diagnostic using the generator’s probabilities. This is neither an outcome oracle nor an optimal multi-round policy. |

Read `standard` for the main case. `shared` uses one uniform draw per group, creating correlated results at fixed marginal probabilities. `uninformative` sets all true probabilities to 0.55 while leaving the fitted predictors unchanged. `reversal` deliberately makes the true rate one minus the original. Context counts of 125, 2,000 and 10,000 redraw the graph and record metadata. Each count is a different workload. Compare policies within the same workload. With 10,000 groups, every case needs its own evidence, so 270 returned records can route at most 270 cases.

The independent holdout also tests a reversal beginning at minute eight. The adaptive policy starts with equal weight on the trees and the constant rule. After each round it multiplies the odds by the likelihood ratio of the completed requests. It then allows a 2% chance of switching to the other expert. For each possible next job it averages the two experts’ marginal gains, recomputing overlap separately under each one. A single result counts once in the update regardless of the number of cases it routes. Shared failures can make the product likelihood overconfident. This is a toy model, with no production guarantee.

The proposal for a neural model with shared context and response-time prediction in the research note is separate from the two trained classifiers. The CPU benchmark measures warm probability scoring plus one 16-slot batch on a prebuilt sparse graph. Its results exclude training, building the map, network delays, verification, remediation and human work.

## From one observed result to many revised forecasts

`transfer.py` works with a small number of shared regimes. For one observed outcome y, multiply each regime's prior by its likelihood of y and normalize once. Multiplying the resulting vector by the case-by-regime matrix revises every conditional forecast in the family. This assumes each other case's outcome is independent of y given the regime. The function returns all outcomes at once for planning. A test checks that the average posterior forecast recovers the prior across 10,000 rows.

The example concerns a known invoice layout problem. A family is width-sensitive with prior probability 0.20. A current check clips the last digit with probability 0.90 in that regime and 0.05 otherwise. A different branch needs expedited layout review with probability 0.80 in that regime and 0.10 otherwise. The two outcomes are conditionally independent. A regular slot costs ten units in delay when early help is needed and zero otherwise. Reserving an expedited slot costs four either way. The separate branch always gets its own check. Changing the priority of a review does not verify any fact about that branch. These illustrative probabilities were chosen by hand. The program checks the posterior calculation against direct enumeration of the eight possible worlds.

## Can the queue keep up with arrivals?

`flow.py` uses 64 new queues, beginning at seed 94000. It samples arrival times independently with seed 1000000 plus the queue seed. Of the same 10,000 decisions, 5,500 are waiting at the start. Another 300 arrive at the beginning of each minute. The scheduler sees only work already present. Each completed request remains eligible for matching arrivals throughout the window, with no changes in scope. The no-cache comparison discards facts for later arrivals. All jobs are still single-use opportunities. The comparison allows each scheduler to replan as its queue changes.

At the end of each minute at most 250 handoffs are accepted. Unused capacity expires. There is no prioritization or acceptance cost difference in this example. No outcome past acceptance is modeled. At every step, total cases seen equal the sum of those waiting for evidence, those awaiting acceptance and those already accepted. The combined backlog can fall only if cumulative acceptance exceeds cumulative arrivals. These numbers illustrate a bottleneck and do not estimate a sustainable long-run rate. In particular, unlinked cases require separate human capacity.

## Method references

The study applies established decision theory and experimental design to a proposed workflow.

- R. A. Howard, [Information Value Theory](https://doi.org/10.1109/TSSC.1966.300074), 1966.
- G. L. Nemhauser, L. A. Wolsey and M. L. Fisher, [An analysis of approximations for maximizing submodular set functions I](https://doi.org/10.1007/BF01588971), 1978. The cardinality guarantee concerns the modeled one-round coverage objective.
- D. Golovin and A. Krause, [Adaptive Submodularity](https://doi.org/10.1613/jair.3278), 2011. The general multi-round setting here has no claimed greedy guarantee.
- C. Guo et al., [On Calibration of Modern Neural Networks](https://proceedings.mlr.press/v70/guo17a.html), 2017. Background on calibration. The experiment fits a logistic map on log odds.
