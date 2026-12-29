# How far can one answer travel?

This offline study checks whether a proposed one-pixel placement limit can inform other **invoice regression drafts**. The incident that elicited the answer is outside the 8,285 pending cases. A draft here contains only the limit for an intact, correct amount. Every case remains pending. The program has no path to edit a queue, contact a reviewer, approve a release or update another model.

The central distinction is between **a mistaken answer about the first incident** and **a correct answer with exceptions elsewhere**. The ML model ranks independent records to consult. The separate eligibility check has no argument for a model score.

## Quick start

Run these commands in the extracted directory. The replay uses only the standard library and was tested with Python 3.12.14 on Linux. Use a fresh directory for each replay.

~~~sh
python3 demo.py --compare
python3 demo.py wrong_at_origin
python3 demo.py same_setup_exception
python3 demo.py first_only
python3 demo.py single_amount --case 2
python3 demo.py profile_only --case 2
python3 demo.py independent_catalogue --case 6
python3 -m unittest -q
python3 replay.py my-replay
python3 repeat.py my-replication
~~~

The replay compares all ten main result files. The optional final command runs 32 additional paired simulations and generates two files to compare with replication/. Random seeds and tie breaks are fixed. Python version differences can affect byte-for-byte output. The first case with known, eligible billing settings is case 2. Its configuration supplies the illustration's setup, Nimbus Roman at 20 px and amount A. It stays in the queue. The original incident is a separate synthetic occurrence.

## Evidence and assumptions

- The queue comes from the earlier invoice study. Its assignment of contexts, inventory, case restrictions, review history and proposed policies are synthetic. Archived positions summarize measured output from the earlier renderer. No later product verdict is an input to the new model.
- The previous data contain no usable history of independently graded engineer answers. To demonstrate fitting and testing, a separate generator creates hypothetical historical releases. All approval records, provenance, time limits, disagreements, authorities, frequencies and simulations in this experiment are artificial. No result estimates a human's accuracy or a production error rate.
- The fixed context C8 means the v1 on-screen billing card. There are 24 supported setups across six fonts and four sizes. For each setup and amount A to D, the candidate limits are 0 through 4 whole pixels. Placement acceptance is assumed monotone. Other requirements stay outside this calculation.
- An engine report that the amount moved one pixel measures behavior. Only an independently approved expected outcome says whether that move is allowed. An image, a merged fix, a copied ticket or a test written from the engineer's answer cannot independently establish intent.
- A cell such as P17-A is the pair of setup 17 and amount A. A target ruling in the simulation explicitly covers that pair across otherwise eligible branches. A lone incident observation cannot acquire this meaning by matching metadata. If product edition, branch, location or another variable also changes the policy, the cell definition must be refined. Missing or conflicting scope information calls for review.

## Recognizing a wrong or overbroad answer

A confirmed acceptance of +1 leaves four limits, 1 to 4. A confirmed rejection of +2 leaves just 1 when combined with that acceptance. If +2 is accepted locally, the proposed maximum of 1 conflicts with the record. If the local pair pins the limit at 1 and another relevant context accepts +2, the proposal is too broad or its supporting records conflict. Hold the proposed expansion until the conflict is reconciled. A disagreement alone does not say which person or document is wrong.

Four separate inputs enter the check in check.py.

1. A proposal states the value and the claimed scope. An empty scope means only the original incident. An absent scope is ambiguous. Neither supports another case.
2. The original incident has its own approved expected outcomes. Fresh, attributable evidence must uniquely identify the proposed value.
3. A current, independent requirement specifies the applicable version, value and scope. A stale requirement or one derived from the original reply is excluded.
4. Each requested setup and amount must have independent boundary rulings that agree with the value. All required amounts in a case must qualify. A unit outside the proposed scope or the approved scope cannot inherit the limit.

This is deliberately conservative. The exercise treats an incorrect or untrusted broad assertion as expensive. A narrower proposal may be reconsidered after review. A trusted counterexample to the asserted scope suspends the broad proposal. A withdrawal without a contrary verdict removes only the dependent drafts. No other product rules, model weights or printed-billing drafts are adjusted in either case.

The fixture provides the full set of underlying source families for each record. Overlap with the proposed answer disqualifies a record as independent proof. Reusing a local ruling as a target ruling, or the policy as the independent check, supplies no additional support. Repeated copies cannot vote. A real implementation needs an independently maintained, versioned record of ancestry and authority. Declared metadata can be wrong. Disjoint identifiers alone do not demonstrate statistical independence.

## What the queue permits

| Example | Placement drafts supported | Meaning |
|---|---:|---|
| Reply only, 100 copies, wrong locally or first incident only | 0 | Hold any expansion |
| Same setup or different setup contradicts broad proposal | 0 | Resolve the conflict |
| Independent requirement and check for P17-A | 5 | Five more need at least one other amount |
| Full coverage for all four amounts on P17 | 15 | One branch, 15 cases |
| Coverage for every requested pair | 330 | 610 eligible cases still lack setups |
| Withdraw the +2 ruling on P00-A | 284 | 46 drafts lose support |
| Contrary decision on P00-A | 0 | Suspend the broad proposal |

In the 8,285-row example, 7,280 cases belong to other contexts, 65 billing cases require local decisions and 940 are potential recipients. The 330 with known inventory contain 550 amount requests covering 75 distinct setup-and-amount pairs. The full 96-pair catalogue produces the same set of eligible drafts as the smaller 75-pair set. There are 150 relevant boundary verdicts. These are evidence requirements, not an estimate of new tests, engineer questions or execution time. Even complete placement evidence never establishes that other obligations passed.

## Fitting a model and examining its limits

Every synthetic family proposes a one-pixel cap. A small categorical model estimates the probability of a local contradiction and, among locally correct answers, the probability that at least one requested pair has an exception. Families are grouped by whether the proposer referred to a single example, recalled a rule or cited a document. A citation is a cue, not independent validation of the document. The model uses no engineer identifiers.

Each probability is a smoothed frequency, (positive families + strength × pooled rate) / (families + strength). Pooled rates have one pseudo-observation per class. Smoothing minimizes mean Brier loss across the two tasks on 1,050 validation families following 4,200 training families. Each family contributes once per applicable task. A Brier score is mean squared error of binary probability predictions. Lower is better.

To prioritize records after the local check, estimate the mismatch frequency of each target among training families with the same release-note cue and no contradiction on earlier checks. Shrink toward the pooled frequency among remaining locally correct families with ten pseudo-observations. Select the highest-risk remaining target. Break ties by demand and identifier. Stop on a contradiction. This ranks reviews under equal cost. Its predictions never change eligible scope.

The generator draws a release-note cue about a font, size or amount. In the ordinary synthetic block this cue is informative about where an exception occurs. A second block weakens historical reliability and breaks that association. Parameters are explicit in simulated_history.py. The model is fitted before generating either set of later labels. The varied baseline starts in the named group and next chooses the most previously unseen font, size and amount values, breaking ties by queue demand. It was added after examining the first comparisons. Treat these as exploratory comparisons.

| Synthetic block | Families | Wrong locally | Locally correct with exceptions | ML catches in five | Varied baseline catches in five |
|---|---:|---:|---:|---:|---:|
| Later | 2,100 | 220 | 608 | 509 | 514 |
| Changed distribution | 2,100 | 393 | 826 | 417 | 440 |

Of 1,880 locally correct answers in the first block, 509 were stopped by five ML-ranked comparisons. Among the remaining 1,371, there were 99 with unobserved exceptions, or 7.2%. The same rate was 409/1,290 or 31.7% in the changed block. Under both generators five varied comparisons detected more exceptions than five ML-ranked comparisons. This is a reason to retain simple baselines and test performance on later independent families.

## Repetition with the ranking methods fixed

Each independent repetition adds one million times the repetition index to the four random seeds, refits the same models, then tests both ranking methods on identical new families. The first sample is excluded. The volume baseline always chooses the five most requested cells. The workload and the simulation assumptions stay fixed.

| Across 32 repeats | Overbroad answers | ML detected | Varied detected | Busiest detected |
|---|---:|---:|---:|---:|
| Ordinary | 19,666 | 83.27% | 83.85% | 52.89% |
| Shifted | 27,299 | 51.66% | 52.95% | 37.06% |

Under ordinary assumptions, the varied baseline found more exceptions in 23 repeats, the model won seven and two were ties. Under changed assumptions the split was 26 versus six. The paired mean difference in detection rates, model minus varied in percentage points, was -0.58 with a Monte Carlo standard error of 0.18 in the ordinary block and -1.30 with an error of 0.25 in the changed block. These errors quantify random sampling under the chosen generator. They do not quantify performance on real reviews. The simulation provides no evidence for choosing this model over the simpler varied checks.

## Why passing five checks cannot approve all cases

Place one unreported exception at each of 75 possible pairs in turn. Every five-distinct-pair schedule observes five such exceptions and cannot see the other 70. The replay checks 29 schedules. Requiring complete direct evidence prevents an unobserved pair from becoming a draft in this test. This property follows from the design. A correct result here cannot establish that an actual organization has current sources.

A separate common-error stress example assumes all records appear current but a real requirement for P00-A changed without notice. The old and new policies yield identical model inputs. Forty-six provisional placement drafts would then be wrong. Fresh independent checks and a way to invalidate decisions by source are still needed. This study does not estimate how often such failures occur.

## Reproduction and files

- input/queue.csv, profiles.csv and amounts.csv preserve queue membership and the reported inventory. A blank profile is unknown. input/archived_positions.csv holds the acceptance masks of 20 candidate image rules on the earlier +1 and +2 outputs. The 192 masks validate the placement interpretation. The approvals remain simulated separately.
- check.py enforces the scope and evidence constraints. scenarios.py defines 22 hypothetical packets. ledger.py validates the queue. experiment.py creates the audit. Each row in results/case_impact.csv is a hypothetical comparison across different scenarios. DRAFT_LIMIT means that the placement clause has support for all required amounts. PARTIAL is still held. Only the column for the independent catalogue supplies the listed evidence dependencies.
- results/scenarios.csv and summary.json contain decisions and counts. results/withdrawals.csv names the affected case IDs for every removal. results/single_exception.csv compares schedules. Its exposure column sums row errors across 75 different worlds, so it is not a count of unique cases.
- triage_order.py implements fitting. simulated_history.py generates and grades families. results/model.json, review_order.csv, model_audit.json, observed_rates.csv and exception_detection.csv report estimates, review choices, comparisons, calibration by group and the first disagreement for each overbroad answer. A blank hit means no disagreement among the first five.
- Optional input reconstruction from the two earlier unpacked labs uses `python3 extract.py ../invoice-intent-lab ../invoice-confidence-lab new-input`. No previous files are needed for the bundled replay.
