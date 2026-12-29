# Learning intent from past repairs

**This is an offline experiment with synthetic invoice cases.** A small C program supplied the measured opacity fields. I simulated the review decisions, scope metadata, requirement changes, rollout, queue and independent scoring policy. The lab learns which layouts customers could accept within a small family of rules. No production backlog, vulnerabilities or patch authorizations are represented.

## See one decision transfer

Use Python 3 with NumPy. The recorded environment used Python 3.12.14, NumPy 2.3.5 and Linux. If necessary, install requirements.txt in a virtual environment. Everything below runs offline once NumPy is present. Choose a fresh directory for each replay.

~~~sh
python3 demo.py
python3 demo.py 1420 --c9 yes
python3 demo.py 1420 --c9 no
python3 -m unittest -v
python3 replay.py my-replay
~~~

The four default case IDs have the same font, size, input amounts and measured outputs. Each case has a different requirement. The two-pixel move fails for case 9139, passes for 7048 and goes to review for 1420 and 8110. The last two differ. Case 1420 has two plausible limits. Case 8110 has no applicable history. An answer about the whole C9 product context can resolve 1420. It cannot resolve 8110.

The replay reads prior decisions, generates drafts without any later outputs available in the training folder, tries both answers, then adds the separate evaluation data. It compares 26 files byte for byte against the recorded study. Different versions of Python or NumPy may change serialized data. The 41 unit tests cover support boundaries, changed revisions, conflicting and duplicate labels, partial oracles, missing measurements, scope, unseen exceptions, direct versus incremental recomputation and the independent scoring implementation.

## What the learner sees

A history record links an earlier accepted reference to a before and an after image for the same input, the decision date, the context and the family of changes. The review history gives a relationship. It never supplies the displacement limit as a training feature.

| Attributed decision | Before | After |
|---|---|---|
| Confirmed repair | Reject | Accept |
| Confirmed regression | Accept | Reject |
| Approved variation | Accept | Accept |
| Merge alone or unexplained rollback | Unknown | Unknown |

These are assumptions about explicitly reviewed examples. Many actual repairs have unrelated differences and many reversions have multiple causes. Use the narrowest justified claim. An absent report carries no approval here.

At a simulated day-60 cutoff, 152 records yield 64 distinct usable episodes after removing 64 copies, 16 uninformative events and eight late decisions. The 64 include 32 repairs, 16 approved variations and 16 regressions. The time of disposition controls availability. Repeated reports supply no extra votes. All approvals are simulated as reliable. The ordinary historical amounts are separate from the four later invoice amounts.

The files data/episodes.csv and data/episodes.npz use the record column to link metadata to three 40 by 200 opacity planes. The first plane is the trusted full rendering. The other two are the historical pair. Full images, clipped totals and transpositions come from the earlier invoice study. Controlled translations were computed from the full fields. The older measured two- and three-pixel shifts verify that transformation. This identification of lost digits and changes in amount is specific to this renderer.

## Learning and evidence sharing

The model uses a finite, hand-selected language. Each of 20 rules chooses exact image versus 17 layout summaries, whether a cropped 112 px preview is acceptable, and a maximum whole-pixel move to the right between zero and four. For one decision keep every rule that agrees with both halves of the pair. For an exact context intersect those sets across eligible episodes. The empty set means conflicting evidence or an inadequate rule language. A context with no examples also requires review.

The Bayesian model estimates whether each of three metadata attributes is needed to share a rule. The attributes are paper or screen, table or card, and orders or billing feed. Each revision has a separate model. All eight subsets of the three attributes have the same prior. Each resulting group gets an independent uniform prior over the 20 rules. A group with n consistent rules contributes n/20 to its partition's likelihood. The product over groups, normalized over partitions, gives the posterior. Each consistent rule inside each group receives equal conditional weight. The implementation uses exact fractions for this calculation.

On revision one, the partition using medium and layout has weight 8000/8003. Retaining feed as well has weight 3/8003. This preference for simpler explanations depends on the selected prior and rule menu. The model assigns a three-pixel limit 99.964% posterior mass for C8 without ever seeing a C8 review. That is a conditional model probability. It has no measured calibration guarantee.

The main oracle keeps all locally compatible rules. Cross-context predictions inform ranking and the comparison of possible questions. At least one direct, in-scope episode is required to evaluate anything. Every surviving rule must agree on an output before the oracle says PASS or FAIL. A partial oracle can decide an intact amount and still defer its placement. A contradictory decision quarantines that context. A missing profile, different revision, absent observation, incomplete amount set or local-only obligation triggers REVIEW. Every requested amount must satisfy the same rule. A caller must establish metadata independently. This offline study supplies its own fixture metadata.

An independent interval fit in explain.py aligns intact images, then learns the lower bound from the largest approved displacement and the upper bound from one less than the smallest rejected displacement. This calculation assumes monotonicity and uses no menu of possible limits. Clipped and swapped images provide no position bound. Without a negative example, there is no learned upper bound. Its results agree with the finite learner in all eight observed contexts. R080 and R081 are enough to see why C9 is ambiguous. A one-pixel shift was approved. A three-pixel shift was rejected.

## Two different workloads

The original 64 paired synthetic queues contain 530,251 waiting case rows in total, an average of 8,285.171875 per queue. The original saved example has 8,248. The additional 8,285-row illustration is the first subsequent seed with that length, 22645. It is excluded from the averages. Each branch received one simulated context from nine equally likely choices, independent of inventory and case type. Each queue uses a separate seed. The same learned model serves them all. A case row represents demand for a comparison, not an independent observation of product intent.

The illustration has 1,796 cases with one compatible rule and a confirmed profile, 3,376 with one rule and missing inventory, 584 with partial rules and a confirmed profile, 1,089 with partial rules and missing inventory, 940 without applicable history and 500 restricted to a local decision. These six groups are disjoint. The 6,845 possible drafts comprise 72 combinations of policy and required amounts. After adding exact inventory, 871 distinct bound records cover 2,380 cases. The other 4,465 have unbound templates. No draft changes a case result from PENDING.

The four amounts are A ($1,024.87), B ($17.99), C ($313.59) and D ($8,888.88). The 24 known profiles cover six font families at four sizes. I regenerated 96 full 144 px reference outputs and treated them as accepted. This keeps the underlying amount comparison fixed, including the two shorter formats outside the previous learned appearance model.

## Choosing one clarification

The objective is to maximize the smaller number of additional uniquely specified, inventory-confirmed cases under either answer. Candidates ask about an intact amount moving one to four pixels to the right within a supported partial context. A simulated reviewer may clarify a whole scope. An answer about a single branch would have narrower reach.

For C9 the two-pixel question distinguishes the last two limits. Either answer determines the rule for 864 cases. Of these, 269 have confirmed inventory and 595 still need it. The two possible updates are in revision/. Both were compared with full recomputation. In contrast, C4 has three plausible limits. Rejecting two pixels specifies 315 more bound cases. Accepting two leaves a limit of two or three pixels possible and specifies zero additional cases. Expected gain under this model favors the riskier C4 question. The minimum-gain objective favors C9. Business costs and reviewer effort could change this choice.

## Independent evaluation and limitations

I froze the drafts before collecting 672 later measurements across seven variants, 24 profiles and four inputs. The variants are a narrow layout, a restored layout, four intact translations and another amount. Each of the nine policies is scored on these same measurements, giving 6,048 policy comparisons. The cases are correlated. The evaluation benchmarks agreement with deliberately chosen requirements and one renderer. The audit does not measure future production accuracy.

The initial scoped oracle decided 5,088 comparisons, agreed with the simulated policy on those and deferred 960. A 95% cutoff made 192 false passes on the unseen C8 exception. Simply reusing the prior revision for C9 made 192 false passes too. When a known C7 policy silently changed, the guarded oracle also made 192 false passes. A recorded requirement version matters. The stable counterfactual for C8 and the silent change for C7 are separate controls. The 192 counts reflect 96 profile and amount combinations evaluated at two disallowed positions in one context.

Run python3 timing.py my-timing to repeat the warm microbenchmark. The original raw timings are in performance/timing.json. The medians were 77.55 ms to read and learn the small history including ablations, 46.47 ms to load, assign and index the 8,285-case queue with an existing model, and 1.98 ms to compute the revised policy and prepare 864 changed records with the index already resident. Four warmups and 41 trials per phase were run independently on one hosted Linux x86-64 environment with single-thread numerical settings. These values exclude imports, rendering, review, network, writing results and downstream checks. They are not response-time targets.

## File guide and optional reconstruction

- Run python3 catalog.py my-cases.csv for a readable export of the 8,285-row illustration. Blank template fields mark a withheld draft. The two C9 columns show alternative decisions for eligible examples only.

- frozen/example.csv and frozen/saved.csv contain the per-case views. Each draft ID points into the corresponding library JSON. The scope points into frozen/model.json, which supplies the rules and historical family IDs. The IDs lead to data/episodes.csv and frozen/trace.csv.
- frozen/all_queues.csv holds all 64 benchmark results. frozen/example_options.csv compares possible questions. explanation/ holds the independent intervals and a historical availability replay with a fixed synthetic queue.
- learn.py, previous_rules.py, drafts.py and runtime.py perform inference, construct the draft library and evaluate the recorded examples. update.py uses a reverse index for a scoped clarification. experiment.py records predictions before opening fixture/audit_truth.json. results/ contains the comparisons.
- The recorded package works without earlier studies. To regenerate its inputs, fixture/queues.py accepts the unpacked next-invoice-tests directory and a new output path. It requires that study's Python dependencies. fixture/history.py accepts the earlier invoice-oracle-lab/challenge directory and a new output path. The two earlier packages are optional.
- To recapture the images, run python3 fixture/collect.py my-anchors and python3 fixture/collect.py my-later --evaluation. This requires Linux, cc, fc-match, Cairo 1.18.4 and the six font files listed in fixture/archive.json. The reproducibility check compared all recorded measurements and histories against fresh reconstructions. A compiler change may affect executable digests.
