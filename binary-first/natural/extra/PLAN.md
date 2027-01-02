# Additional practical applications

This is a separate follow-up with [eight new requests](requests.py). Use
the same frozen server and language guide as the main study. Four
requests are in English. Four use Spanish, French, Chinese and German.
They ask for file-format conversion, stateful transactions, line matching
and analysis of real repository data. There is no translated pair design.
Do not infer cross-language accuracy from these numbers.

* Send only the complete original prompt and the same generic manual.
  Use the same first call, then at most two retries, following the main
  [protocol](../study/PROTOCOL.md). Keep failures and first attempts.
  No natural-language model sees a reference implementation, task
  catalogue, a previous application's solution or hidden examples.
* Separately have the assistant author its own answers using the general
  response grammar, one answer per request. Record their digests before
  running the checks. If revised later, preserve the initial attempt
  and report what changed. Do not count them as the offline model's work.
* Freeze two visible cases, at least four additional boundary inputs,
  at least 24 additional seeded generated cases and one practical
  workload per request before sampling the language model. Evaluate
  exact output bytes and exit codes. Preserve failing cases.
* Execute all valid answers before reconstruction, then verify every
  successful program with the independent evaluator on the smaller
  inputs and with GCC and TinyCC on both C representations on all inputs.
  Include only wholly correct applications in the speed comparison.
* Use the same [timing design](../study/TIMING.md), in a separate run,
  for all successful applications from both tracks. The assistant
  track here also uses expression syntax. Cold CLI replay is timed on
  both tracks using the saved text. Preserve the separate sample
  sizes. Do not pool these tasks with the first experiment's scores.

No score from the original collection was consulted before selecting
these tasks. Some authors, data sources, and programming concepts are
shared. These remain in-project tests, not an independent replication.
