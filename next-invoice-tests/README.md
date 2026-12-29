# Choosing the next invoice regression test

This is an offline, finite decision problem for the previously reported **invoice layout** cases in the evidence map study. It chooses among four predefined checks on one layout revision. It never takes external targets or performs security testing. Every queue and inventory entry is synthetic. The old/new comparison measurements were already recorded by the previous invoice experiment. This study makes **zero new renderer calls**.

The reference replay models a team that only has access to eight released records at the end of the previous study. The other measurements are a hidden audit set. A planned result only has value if an actual, current, in-scope comparison is obtained. If a trusted copy of such a result is already available, use it first. Estimates never establish scope, and a layout comparison cannot validate remediation of a vulnerability.

## The quickest way to read the answer

1. Open `reference/renewal/next_test_order.csv`. This is a **single ordered plan** for the saved synthetic queue. Steps 1 through 24 request four amounts at one font and size per step. Each permits 16 branch inventory confirmations. Steps 25 through 36 require only additional inventory confirmations. Branch IDs and step numbers are on every row.
2. `reference/renewal/case_trace.csv` traces all 8,248 cases waiting at the previous snapshot. A row can advance only after its profile has both a complete new test record and a current branch confirmation. `inventory_step=0` denotes already known inventory. `ready_step` is the later of the two steps. The 500 local-only cases have no shared completion step. The layout column is a retrospective audit. It is never a priority input.
3. `reference/renewal/lookup_requests.csv` lists all 571 branch queries in order. `additional_lookups.csv` isolates the final 187, which depend on capacity beyond the 24 testing rounds. No extra test job is created to earn a lookup.
4. For a separate question, open `reference/budget_frontier.csv`. Each row is a separate optimal plan for a *fixed snapshot* and a particular budget. Adjacent budgets can change the composition of a plan. Do not concatenate these rows. `reference/suite_order.csv` is the nested full-inventory plan before expiry. It answers a different question than the renewal schedule.

## Reproduce

The files under `inputs` contain the archived observations and previous decisions. The run used Python 3.12.14 on Linux, the versions in `requirements.txt`, and one numerical thread. After installation, no network or C compiler is needed. Choose an unused path for each new output directory.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest -v
.venv/bin/python run.py my-results
.venv/bin/python stream.py my-results/renewal
.venv/bin/python report.py my-results
```

Use `--runs 2` on both run.py and stream.py for a smoke test. Full evaluation uses the same 64 seeds, 22500 through 22563. The tests use the packaged reference data. Floating-point and tie differences are possible on other platforms.

The previous study compiled a renderer with 144 px for the total and a revision with 112 px. It measured 24 font families at four sizes, reserving six families for evaluation. Each evaluated family at each of 18, 20, 22 and 24 px gives a profile. The four held-out comparisons are A ($1,024.87), B ($17.99), C ($313.59) and D ($8,888.88). One comparison evaluates one amount on one old/new pair. One configuration batch can send all four amounts to one candidate invocation. Without stored baseline outputs, a corresponding original invocation is needed too. This counts comparisons and process starts, not seconds of CPU time.

## How current knowledge is reconstructed

The previous map used 17 aggregate layout measurements from the original program. It learned an inverse covariance of within-profile variation and calibrated distances against held-out families. A catalogue of old measurements yields a distribution over 24 profiles. It is used for ordering only. The possible profiles are deliberately finite and each is represented. Typical deployments may have unknown profiles, inconsistent records or failed lookups.

Each queue holds 10,000 decisions in 1,000 synthetic branches. The previous study had 300 confirmed branch records at intake and allowed 16 confirmations at each of eight arrivals. `offline.recover` reconstructs the previous state using the old measurements, with **all new comparison outcomes replaced by zeros**. It checks agreement on the original 64 endpoints and on the individual cases of the first queue. The hidden current registry is separated from the planner. A simulated lookup reveals only requested branch IDs. The archived changed-pixel counts are opened after the plans are chosen, for a layout audit.

At the saved snapshot 1,752 cases were supported and 8,248 remained. One unconfirmed branch had only a local obligation, so only 571 of the 572 missing profiles could matter for shared checks. All 571 confirmations would recover 317 additional cases from the eight earlier records while valid. Another 7,431 cases need tests. The other 500 are local-only. The 64-queue means are in `reference/summary.json`. No single queue is the mean.

## Two timing scenarios

### Fixed snapshot before expiry

Here the evidence state is frozen at receipt eight. Current records remain valid for this calculation. The alternatives represent a simultaneous planning decision, not a claim about the time available to finish it.

Let n(h,r) be the count of waiting or previously supported cases with confirmed profile h and requirement mask r, excluding local-only rows. A chosen record must contain every bit of r. Let E(h) be current coverage and T(h) a new complete scope that preserves the previous coverage. For each profile there are at most 16 subsets of A through D. Value is the number covered by T but not E. A four-test requirement earns nothing for a partial match. When only some inventories are known, use the confirmed counts for immediate value. For forecasting eventual demand, multiply unconfirmed branch counts by their estimated profile probabilities. That forecast gets credit only when inventory is confirmed.

- `fresh` preserves a single authoritative record per profile. Existing records can be left alone at zero cost. A replacement is a fresh run of all the tests in its new scope, including previously covered ones. Earlier partial results cannot be joined silently.
- `extend` is a policy sensitivity. Only if a valid, unchanged run can be extended with exact provenance does a replacement cost just the newly added amounts. This is an explicit relaxation of the original rule.
- `launch` charges one unit per distinct configuration, always requesting all four comparisons in that invocation. The original and candidate are separate binaries. If both must run, multiply the process count by two.

For each exact spend the dynamic program keeps the highest sum of values after considering each profile in turn. Prefix maxima yield the best plan under each budget. Because the profile groups are disjoint and each local option is enumerated, this is an exact fixed-snapshot optimizer. For each full-coverage solution, the implementation checks an independent lower bound from the union of required amounts in each profile. All 24 profiles have at least one outstanding need for ABCD across all 64 queues. This proves 96 fresh comparisons or 24 profile batches. If extension is explicitly permitted, subtract the 18 still-current comparisons once, leaving 78. Only under this alternative does adding D to an ABC record alone satisfy an ABCD row.

The 'as_saved' inventory setting uses the 428 current profiles already confirmed. 'confirmed' models fetching every relevant missing inventory first. It excludes the cost of those lookups from test counts, and always reports the number of lookups separately. At full confirmation 31 fresh comparisons can cover at least half the 7,431 test-dependent cases in the saved example. The optimum for 90% costs 71. An optimal one-comparison stop and an optimal full-coverage path are different choices. A short final record that later must be superseded can create repeat work.

### Joint next move

`optimizer.joint_one` enumerates the possible additional single tests or complete profile batches. For each alternative it counts the known cases newly covered. For each missing inventory it calculates the expected number of cases that a lookup could verify across all resulting valid records. Since branches own disjoint cases and lookup costs are equal, the largest 16 such gains give the optimal lookup set for this one-step estimate. The best test and lookup set are chosen together. `reference/example.json` supplies the actual branch IDs. Inventory alone, one test plus inventory, and a full batch plus inventory are alternatives at the same snapshot. Never add their outcomes. `reference/inventory_path.csv` instead orders lookups to reuse existing records first.

The one-step optimum is conditional on the forecast probabilities, guaranteed lookup success and conclusive tests. The realized gain can differ. Forecasts can be badly calibrated. Each nonlocal case requires the complete requested comparison even if one amount has already changed. A claim about a complete result is never inferred from a prediction. Hard time limits and urgent work must be handled separately.

### Renewal after the eighth record expires

In the previous simulator the first eight records expire at step 9. This extension withdraws all eight when new testing begins, so the 1,752 previously answered cases require re-confirmation too. New complete records are assumed stable through the new review window and the final metadata lookups. If a build, requirement, policy or profile changes, recalculate against current valid records. The scenario has one new conclusive record per tested profile and 16 successful inventory lookups per step. Those are modeling assumptions, not measured times or service levels.

The 24 planned batches permit 384 confirmations. At completion every tested profile has a full record. Thus no policy can do better for terminal coverage than choosing the 384 largest missing branches by nonlocal case count. Three policies reserve that set, then vary the order. The mean endpoints are in `reference/renewal/renewal.json` with raw runs in `renewal.csv`.

- `original_waiting` prioritizes the original unanswered rows. It still verifies previously answered rows when their records return. This is the schedule in next_test_order.csv.
- `reserved` treats previously answered and unanswered rows equally after expiry.
- `size_first` uses the same terminal set and a uniform profile distribution.
- `myopic` has no terminal reservation. It seeks the biggest immediate forecast gain across all branches and can finish with fewer verified cases.

The proof of optimality covers the endpoint with these full suites and the stated lookup cap. It does not establish that the intermediate order is globally optimal. With the original-waiting strategy, 7,123 of the original 8,248 pending cases are covered by step 24 in the saved example. All 1,752 earlier cases are accounted for again. The remaining 625 shareable cases need 187 extra confirmations. The last 12 inventory-only steps are conditional on extra lookup capacity while the new test results remain valid. No repeated renderer jobs are needed. All 500 local-only questions require separate handling.

## Files and checks

- `learn.py`, `queue_lab.py`, `links.py` reproduce the prior invoice experiment and scope rules. The new planner is in `optimizer.py`. `offline.py` separates old data, the simulated inventory and the information visible to a planner.
- `run.py` evaluates one-step and fixed-budget plans. `stream.py` evaluates the expiry scenario. `report.py` reconciles the results by case and exports the schedule and lookup requests.
- `reference/paired_queues.csv` contains experiment endpoints. Columns starting with dp, forecast_choice and known_choice evaluate planned comparisons under full subsequent verification, holding the budget fixed. Their values count test gains alone. Columns ending in uniform use a uniform profile distribution instead of the learned distribution at the earlier snapshot.
- `reference/remaining_cases.csv` shows the separate fixed-snapshot alternatives. `reference/renewal/case_trace.csv` shows the time-ordered schedule with expiry. They should not be joined as consecutive steps.
- `test_invoice.py` checks 18 properties including comparison with exhaustive search, proof of the lower bound, preservation of local status, no hidden-label selection, expiry, no duplicate branch lookups and the per-case trace.

These numbers are specific to a small invoice program with repeated configurations. They establish no production security performance, time savings or automatic closure decisions.
