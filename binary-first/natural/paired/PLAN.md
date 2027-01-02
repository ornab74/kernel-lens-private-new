# A matched first-answer check of the two archived models

Both weight files should be useful after restoration. The [development
pilot](../development) changed the manual, parser and serving settings
at the same time. A new comparison will give the smaller model the same
current requests, manuals, publisher, tests and per-answer token ceiling
as the larger model. This is a follow-up planned during the 9B collection,
after seeing some 9B example outcomes and the development pilot. It is
separate from the original scoring rules.

## What is fixed

* Use every request in order from [primary](../study/schedule.json),
  [multilingual](../extra/schedule.json) and [interactive](../live/schedule.json).
  These are 16 primary, four paraphrases, six decision-only, eight
  additional batch and eight interactive requests. No best-of selection.
* Pair a new Qwen3-4B-Instruct-2507 first response with the unedited
  Qwen3.5-9B first response already collected for the same request. No
  examples, feedback, application templates, previous answer, search
  or translator. Log all final answers and token counts. Keep truncations.
  Do not regenerate an answer because it fails. Allow an interrupted run
  to resume only missing answers.
* Use the same four-worker capacity, Linux CPU runtime, 8,192 tokens
  per slot, 3,600 maximum completion tokens and per-panel seeds,
  temperatures and manuals. The 4B instruction model runs without
  deliberation. The 9B budget includes up to 2,048 deliberation tokens.
  Both files use Q4_K_M. Record the different engine names. Neither
  publisher trains on these answers.
* Freeze the launcher, collection and scoring code before the first
  new 4B response. Commit the collection before testing generated
  applications. Verify the original 9B report inputs against each
  recorded request. Count a negative decision as correct only for the
  expected exact refusal or clarification. Never execute that proposal.
  Keep decisions separate from programming tasks.
* Use the same batch and interactive checkers on every valid application
  proposal. Record all pass counts and diagnostics, including mismatches.
  A successful response must pass the complete assigned suite. Accept no
  partial scores as successful applications. Write the native verdicts
  and commit them first. Then lift both C forms from the ELF alone and
  recheck every successful application with both compilers. Run the
  [replication corpus](../replication) on each of the five variants.
  Report any additional failure without retroactively changing the
  original score. Keep all these artifacts in this directory.
* Describe the paired results by panel as both successful, only 4B,
  only 9B and neither successful. Report the numbers of completion tokens
  and client-observed median seconds per first request. These are two
  **configurations**. They differ in generation, training, reasoning mode
  and scheduling. The 9B first answers can overlap retries. The 4B panel
  has no retries. These observations cannot isolate parameter count,
  rank all models or measure the rate for arbitrary software.
* On a single pinned CPU after model generation and guest runs, check
  successful 4B programs on their original workload. Use two discarded
  warmups and 24 measured rounds, following the existing batch and
  interactive harnesses. Validate each execution including status and
  output. Record raw samples and medians per program. If a group has no
  successes, report zero eligible programs. Do not mix the new results
  into the registered 9B scores, timings, guest boots or viewer counts.
