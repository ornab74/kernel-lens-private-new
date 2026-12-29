# Learning an invoice regression oracle

An oracle decides whether an observed result meets a stated requirement. This lab generates a small executable oracle from paired invoice inputs and the original program's measured opacity fields. A simulated defect report and three further simulated answers determine which differences are acceptable. Two different sets of answers use the identical field model. That distinction is the subject of the experiment.

Everything here concerns a small C invoice renderer, synthetic dollar amounts and an already known clipping problem. The examples supply no security findings or production approvals. I made the design choices about history, the candidate rule language, scope and review labels to illustrate how a team could supply intent.

## Start with the single file

```sh
python3 learned_invoice_oracle.py
python3 learned_invoice_oracle.py --amount '$4,321.98'
```

This file works on its own and requires only the Python 3 standard library. It contains a compiled prediction model for DejaVu Serif at 24 px and a separate section with six recorded observations. It makes no application calls. With no arguments, it predicts the complete image of $3,260.55 and checks each recorded result against two policies. With a different legal amount, it reports the predicted image digest. A new verdict needs an actual observation in the declared scope.

The independent functions are `expected(amount)` and `decide(amount, observed, scope, policy)`. The expected image consists of 8,000 opacity bytes in row-major order. The example scope specifies font identity, size, rasterizer, viewport and amount format. A caller must establish the real scope independently. Merely copying the expected metadata cannot prove a match. This demonstration supplies no authority for release decisions.

## Teach the rule

The complete lab uses Python 3 and NumPy. The recorded run used Python 3.12.14 and NumPy 2.3.5 on Linux. From the unpacked directory, if needed, install the supplied requirement in a virtual environment. After that, the recorded-data study works offline.

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r requirements.txt
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python3 teach.py
python3 teach.py --reject cut_total digits_swapped --accept right_2
python3 teach.py --reject cut_total digits_swapped right_3 --accept right_2
python3 teach.py --accept right_2 --reject right_1
```

The first command starts with all 20 possible policies. The next two apply illustrative judgments. The final command contradicts the assumed monotone movement allowance and leaves no consistent policy. The script displays which examples the remaining rules accept, which they reject and which require review. It does not change the archived results. Use --save with a new filename to keep a separate decision record.

The candidate rules compare the complete plane or 17 aggregate summaries. Each rule also states whether a 112 px cropped preview can count as a valid result. The largest permitted integer shift to the right is one of 0, 1, 2, 3 or 4 px. These assumptions give 2 times 2 times 5 possibilities. The code does not discover this language by itself. A different business policy could fall outside every candidate.

The worked review uses a separate invoice, $8,362.01. First, the simulated defect brief rules out a visibly clipped final digit. The learner then chooses the question with the greatest binary entropy under a uniform distribution over consistent rules. Rejecting a swapped amount with exactly the same 17 measurements establishes that the summaries are insufficient. Answering two position questions identifies one remaining rule in each example.

- Under the fixed policy, the intact, exact label must remain at the original origin.
- Under the flexible policy, exactly the same intact label can move up to two pixels right.

Those choices require external intent. The recorded outputs alone do not determine which policy applies. The 20 candidates are deliberately small and the answers are assumed reliable. Neither the count of answers nor the observed performance transfers automatically to another application.

## How the visual expectation is learned

The old 17-dimensional summaries could not distinguish every amount. I re-ran the bundled earlier 144 px layout to collect raw 200 by 40 opacity planes for 36 totals in each of 24 font and size profiles. Their summaries were checked against the old archive. This experiment treats the complete historical examples as accepted. No current variant is included in fitting.

For each pixel, the first model considers a constant or a function of one of six digit positions. A position is compatible when seeing the same digit always gives the same pixel value. All compatible positions survive. The learner requires coverage of every legal position and digit. It defers on an unexplained pixel or incompatible predictions. Constants in this representation describe the data. Their importance to the requirement is a separate question.

The archive was missing 8 in position four and 5 in position six. The least represented digits produced $1,608.15. Both new digits now appeared together. In five profiles a few cells could still be attributed to either digit. A search over single-digit changes selected $1,608.10 to separate the remaining hypotheses. In DejaVu Serif at 24 px this resolved pixel (81,14), whose intensity at that position was associated with the fourth digit being 8.

At most 38 ordinary examples were used for a profile. Twelve other archived examples per profile were used for validation. The initial release gate required complete, unambiguous training coverage and exact agreement on all 12 validation images. A profile with unexplained pixels was withheld. The learner serialized slot indices and digit effects for each supported configuration in frozen/learned.npz. It used no stored expected image for the requested test input.

## Why agreement with history is insufficient

For a particular input, let H be all candidate contracts consistent with the evidence. Keep a rule only when its answer agrees with each committed label. On the scoped comparison, return PASS if every remaining rule accepts, FAIL if every rule rejects, and REVIEW for disagreement, empty H, failed preconditions or a missing model. Unanimity is conditional on the language and the supplied facts.

The 112 px incident build serves as the broken baseline. A confirmed violation must now satisfy the intended condition. A previously compliant case must continue to satisfy it. A change that still clips the total does not repair the problem. For a requirement that allows movement, a changed image can be compliant. Track the source of each requirement separately from the observations. Each changing build needs its own check.

The history control deliberately treats 38 clipped outputs as satisfactory. Every rule initially accepts the learned clipping. Enforcing the defect brief leaves zero consistent rules. Stop and reconsider the reference, scope or vocabulary in this situation. A forced choice can institutionalize an existing bug.

## Evaluation

The initial model and the reviews were frozen before the benchmark observations were generated. Each of the 24 profiles received 24 distinct four-digit totals with differing second and third digits for the order control. The worked example is separate. The six observations per amount are the 112 px incident, 128 px revision, intact translations by two or three pixels, a transposition of two digits and the shifted incident build. These ordinary variants are intentionally controlled.

Predictions are written before challenge/withheld.npz is opened for scoring. The scoring reference is the complete 144 px rendering of each new total, with or without an allowed position change according to the selected simulated policy. It shares the same rendering stack. This checks generalization of the learned relation on the chosen cases. It cannot establish correctness of the stack or of the human policy.

- The first model exactly reproduced 528 of the 576 expected planes. It deferred the 48 examples in Open Sans and Noto Sans at 20 px. Across 3,456 variant comparisons it decided 3,168, deferred 288 and disagreed with the applicable simulated score zero times for both policies.
- For the 128 px revision the initial fixed rule identified 72 corrected invoices, 456 preserved and 48 awaiting review. Moving the previously clipped text while keeping the 112 px limit changed all 72 affected images and left all 72 incorrect.
- Copying the incident as the expected result produced 72 false passes and 72 false failures against fixed placement. Even with the correct reference, comparing only the 17 summaries missed 571 of the 576 transpositions. The amount $3,260.55 and its transposition $3,620.55 agree on all 17 summaries while differing at 360 pixels.
- The two intended policies assign different scores in 1,063 comparisons. The unlabeled set of 20 policies deferred each. A second scope experiment asked whether an allowance applies everywhere or only to the reviewed font and size. Both explanations fit the same feedback at that profile. They disagree on 943 otherwise supported comparisons elsewhere. Holding those for review leaves 2,225 agreements, 943 scope questions and 288 cases without a supported initial field model.
- A separate follow-up, chosen after examining the first model's limits, learned the 15 previously unexplained pixels as sums of two adjacent digit effects. It used the same 37 existing examples in each of those two configurations, required a unique full-rank, exact integer fit and checked 12 validation totals. It reproduced all 48 deferred reference images. The frozen extension was also checked on 100 new amounts in each of the two profiles. All 200 matched. The design covers every legal adjacent digit pair at each position. It is not exhaustive over all amounts. This is a separate image-prediction experiment and does not retroactively change the initial verdicts.

## Reproduce

Choose a new destination for every replay. The default uses the packaged raw fields, with no compiler or graphical libraries required.

```sh
python3 -m unittest -v
python3 replay.py my-replay
```

The optional full recapture needs Linux, cc, libcairo.so.2 version 1.18.4, fc-match and the six exact fonts in inputs/archive.json. It verifies the recorded software environment. Recompilation with a different toolchain can change a binary digest. Floating-point and archive compression differences are possible on different systems.

```sh
python3 replay.py my-fresh-replay --recapture
```

Collection cost matters. The recorded study used 864 reconstructed old training fields, 29 added training fields, 288 validation fields and 6 possible review examples. That is 1,187 labeled or historical renders in 59 process launches, with simulated judgments. The benchmark collected 4,039 additional outputs for its independent evaluation and walkthrough. The bad-history control added 38, the later paired-digit check another 200. These counts are for one study run and exclude engineering checks and repeat runs. The learned expectation uses zero new reference executions at prediction time. Each new application result still needs to be observed. No claim is made about net time savings.

## File map

- fields.py, train.py and policies.py learn the opacity functions and the candidate rule set. oracle.py applies a frozen model. teach.py accepts alternate judgments. export_oracle.py emits the portable example using the fixed harness in standalone.txt.
- inputs/ contains archived summaries, the assumed label source and the bad-history control. capture.py and collect.py reproduce the observations in captured/ from invoice.c. examples.py creates the challenge/ observations after the initial model is frozen.
- frozen/ contains the first model, active questions, ambiguity example and validation records. results/ separates predictions from scored outcomes and the single walkthrough. controls/ contains the alternate transfer and history checks.
- pair_rules.py and followup.py implement the separately reported extension in extended/ and more/. replay.py rebuilds the analyses. test_lab.py contains 30 automated checks.
