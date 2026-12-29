# When the model is 99.96% confident

This offline replay uses a synthetic invoice renderer study. A small program supplied the measured images. The histories, product requirements, queues, reviewer authority and replies are simulated. The study illustrates requirements for regression checks. It contains no live cases, messages, or production decisions.

**What can be known before asking?** A rule can get 99.9644% of a model's probability without a single local review. In this example its strongest competitor tells the same story about every earlier review and gives a different answer about a two-pixel move. The discrepancy justifies a question. The history alone cannot establish which answer is right.

## Run the replay

Use the directory containing this README. The bundled replay uses Python's standard library. It was checked with Python 3.12.14 on Linux. The last command creates a fresh directory for the replay. Use an unused directory name.

~~~sh
python3 demo.py
python3 demo.py --answer 1 --authorized --whole-scope
python3 demo.py --answer varies --authorized --whole-scope
python3 demo.py --scope C9
python3 demo.py --objective posterior
python3 demo.py --objective decisions
python3 demo.py --unit branches
python3 demo.py --billing-usable 0.58
python3 -m unittest -v
python3 replay.py my-replay
~~~

The flags describe a hypothetical reply from someone authorized for the entire named scope. The demo writes nothing and sends nothing. Omit either flag, give an unsupported value or say the answer varies and there is no shared update. Restrict the list of scopes **before** ranking if ownership is narrower. For example, use `--scope C4 C9` to exclude all screen-billing questions. A reply for a single installation would require separate review in this example.

The included tests cover history cutoffs and duplicates, contradictory evidence, conditional probability updates, alternative objectives, eligibility and all 8,285 case rows. The replay makes a new plan using only the earlier data, checks 11 files, copies the later data, evaluates the plan and checks five more files. It verifies the original plan again. Small serialization differences are possible on other Python versions or platforms. The failure case was known from an earlier study. This is a retrospective experiment, even though the planning computation excludes later outcomes.

## How to read the result

There are nine invoice contexts. Six have one locally compatible rule. Only the following three leave a choice.

| Context | Reviewed families | Rules still possible | Eligible rows | Top rule mass |
|---|---:|---:|---:|---:|
| C8, screen billing cards v1 | 0 | 20 | 940 | 99.9644% |
| C4, printed billing cards v1 | 8 | 3 | 809 | 99.9750% |
| C9, screen order cards v2 | 8 | 2 | 864 | 50% each |

Each rule selects a rightward shift limit of 0 to 4 whole pixels, full-image matching or equality of 17 layout summaries, and whether a cropped preview can pass. Intersect consistent rule IDs for each distinct earlier review. The 64 retained episodes include 32 repairs, 16 regressions and 16 approved variations. Rule IDs are zero-based indexes into input/evidence.json. This input holds the compatible sets derived from the measured pairs and simulated dispositions. One episode can reject many rules.

The model considers all eight subsets of medium, layout and feed as possible grouping rules, separately by revision. Each subset gets the same prior. Each group within a subset gets an independent uniform prior on 20 rules. Its likelihood factor is the fraction of rules compatible with every record in the group. In v1 the posterior for grouping by medium and layout is 8000/8003. Separating feeds as well gets 3/8003. In the first grouping, C8 inherits the three-pixel rule of C7, a v1 on-screen order card. In the second, C8 has no reviews. Thus the full rule with no crop and a three-pixel cap receives (8000 + 3/20)/8003. Without feed sharing each C8 rule has weight 1/20 under the uniform prior. Neither number is an observed accuracy rate.

A diagnostic marks a high score (at least 95% here) that still allows competing rules locally. Both C4 and C8 trigger it. One later proves correct and one wrong. An actual decision requires applicable evidence and agreement on that decision across compatible rules. Two different allowed rules may agree on a particular output. Version changes, scope conflicts and missing observations must be handled separately. An unrecorded policy change in C7 demonstrates a failure this diagnostic misses.

## Choosing one question

The catalog gives each question one scope and one field. Ask for the maximum shift, the comparison method, the crop rule, or permission for one of four shifts. Exclude questions whose replies are already implied. The replay checks the 12 informative questions against all 120 joint assignments of rules still compatible with the history.

The default objective is the smallest reduction in log rule count over substantive, in-range answers, multiplied by eligible demand. For a question that directly constrains one group, use

~~~text
score = (chance of usable answer / expected effort)
      × eligible rows × log2(rules before / largest surviving set)
~~~

The formula assumes zero usable gain from an unknown response. A numeric maximum and a binary response have equal effort and equal answerability by default. Costs and probabilities can be passed as dictionaries keyed by question name to Snapshot.top. Within the model a numeric answer must be authoritative for all supported setups in scope. The count of rows weights how many drafts need the fact. Repeated rows contribute no additional probability evidence.

**Selected prompt**

> For v1 on-screen billing cards, what is the largest rightward shift in pixels allowed for a complete, correct total across the supported fonts and sizes?

Each valid answer leaves four of 20 rules. The score is 940 log2(5) = 2,182.61. The next distinct scope scores 809 log2(3) = 1,282.23. At equal cost, the first prompt wins when its chance of a usable reply exceeds 58.75% of the second's. If the engineer owns only C9, only that scope is eligible. In C9, asking whether two pixels is acceptable splits two remaining rules and covers 864 cases.

### Why other objectives can choose differently

- `robust` is the default above. The selected prompt also wins with one vote per branch or only rows with known setups. It wins 63 of 64 alternative synthetic queues by eligible rows. These queues change demand while keeping the same history.
- `decisions` counts how many of six binary facts become settled even for the least helpful substantive reply. They are four displacement checks, crop permission and comparison method. A maximum resolves all four displacement checks in C8. This gives the same winner even if some rules had more descriptions than others.
- `posterior` sums each scope's marginal mutual information with the reply under the original joint distribution, weighted by its eligible rows. It favors the two-pixel C9 question, scoring it 864 versus 6.12 for C8. Extreme confidence makes the C8 alternative almost invisible. With `--mix 0.15` it favors C8. This blends in 15% uniform mass over consistent assignments as a sensitivity check. The blend is hypothetical.
- `uniform` averages over locally possible rules with equal weight. `movement_yes_no` uses worst-case log reduction with binary placement questions only. `old` reproduces the earlier objective of guaranteeing more fully specified drafts with known inventory from one yes/no placement decision in a partially supported scope. The earlier question gave 269 such drafts.

## What a one-pixel reply would change

Exactly 940 cases in 112 branches gain a placement limit. Only 330 of those have a known setup. The other two properties remain open. The reply also rules out the global grouping that equated orders and billing. Across 809 printed billing cases the highest model weight falls from 99.9750% to one third. The same three printed rules remain possible. No printed requirement has been authorized. Another 6,036 rows are unchanged, and 500 local-only rows stay separate. All 8,285 stay pending.

The evaluation applies nine policies to the same 672 outputs, producing 6,048 correlated comparisons. These are separate from the pending queue. In the one-pixel scenario the high-score shortcut accepts 192 invalid layouts. The one-pixel reply rejects all of them. It settles 384 previously disputed movement comparisons across all four shifts. A further 210 comparisons already had unanimous votes and were held for lack of any local authority. For this synthetic audit a scoped answer supplies an initial local record, with unanimity still required. No other attribute is inferred from that answer. With a three-pixel policy the original prediction makes zero such mistakes on the same outputs. A silent C7 change creates 192 errors even after a correct C8 reply.

## Evidence for a future error model

There are eight held-out contexts with direct history. None reaches the 99.96% range. The replay uses an explicit support check and does not fit an error probability from those eight checks. For a larger study, save predictions as they would have looked before each review. Hold out whole change families and later product revisions. Label only independently adjudicated disagreements. Train a small regularized error model using support counts, disagreement under alternative groupings, number of distinct rule outcomes, age and scope of evidence. Calibrate and test on successively later groups. Include a random sample of confident decisions to avoid measuring only cases selected for review. Track false passes, false failures, deferrals, review cost and coverage, with uncertainty grouped by episode family. Without relevant calibration data retain an explicit unknown state.

## File guide

- `input/` contains the history, case IDs, context definitions and queue counts. Seed 22645 was the first later illustration with exactly 8,285 rows. It is excluded from the 64 comparison queues.
- `plan/warnings.csv` and `plan/holdouts.csv` contain context diagnostics. `worlds.csv` gives exact prior-to-reply posterior masses. `question_ranking.csv`, `benchmarks.csv` and `sensitivity.csv` record the alternatives. `responses.csv` records the possible replies. `conditional_scores.csv` and `conditional_sharing.csv` contain refits. `case_scope.csv` gives the pre-answer plan.
- `retrospective/` contains later simulated policies, a bit mask per measured output indicating which rules accept it, and independent policy grades. `checks/` contains the retrospective summary, cases, mistakes and comparisons across answers. In `impact.csv` blank rule weights mean local-only. Each weight is the largest mass of any one complete rule, so the leading rule can change or tie.
- `belief.py`, `choice.py`, `advice.py`, `consequences.py` and `audit.py` implement learning, selection, pre-answer planning, hypothetical revision and evaluation.
- Optional input reconstruction from the earlier unpacked lab uses NumPy and `python3 extract.py ../invoice-intent-lab new-data/input`. This is unnecessary for the bundled replay.
