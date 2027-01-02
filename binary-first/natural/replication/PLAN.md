# Will the verified programs keep working on fresh data?

The three panels fix two visible examples and between 20 and 30 further
cases per application. Passing this finite suite can hide mistakes. This
additional test measures how often an implementation that survived
selection still matches its reference on **new inputs**. We designed
it after seeing the assistant solutions and some model responses.
It has no role in proposing a solution, selecting a repair or changing
the original count of solved tasks.

## Fixed input design

* Use each of the 24 batch contracts for 4,096 additional inputs and
  each of the eight interactive contracts for 512 additional sessions.
  This gives 98,304 batch inputs and 4,096 sessions, or **102,400
  task and input pairs**. Within each task discard duplicate inputs
  and any match to a registered case, including visible examples.
  Do not count the same data twice when two models solve the same task.
* Draw from the previously published generators and Python reference
  implementations. Derive the new random stream from the [model archive
  manifest](../backup/manifest.json) and task identity with a separate
  seed prefix. On every other draw for a whitespace-token contract
  change the spacing between tokens, including tabs, CRLF and mixed
  whitespace. For interactive tasks generate 16 through 79 commands
  per session. Keep the inputs within the written contract.
* Commit the expected digests before running the new programs. Record
  the count and a SHA-256 digest for each ordered stream of expected
  input and output byte pairs using unambiguous length prefixes.
  Include command and reply boundaries in interactive streams. Preserve
  enough information to regenerate every test individually.
* Use every application in the published portable catalogs, including
  successful rephrasings and edited answers. Keep the groups separate.
  Retest all selected programs. Do not allow these results to select a
  new response or edit. If two variants share the same bytes we still
  record their program runs separately. Always report denominators.
* Recover both C variants from the checked ELF on disk and compare
  them byte for byte with the published files. In a fresh directory
  build each with GCC and TinyCC. Run the generated executable and
  all four builds on every extra input, requiring the reference output,
  clean standard error and status zero. For the stateful programs use
  one persistent process per session, alternating normal and fragmented
  delivery between sessions, and wait for each reply before the next
  command. Record mismatches and the first failing index for each
  implementation. Report timeouts separately. Do not discard failures.

This is a replication on new data with the **same generators and
oracles**. It shares any mistakes in those oracles. It can detect
overfitting to particular examples but gives no estimate of success on
arbitrary prompts. The number of new inputs is not the number of new
applications. None of the times for this extra run are benchmarks.
