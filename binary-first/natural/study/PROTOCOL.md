# Autonomous request protocol

This protocol extends the [study plan](PLAN.md). The code and input
hashes are in [schedule.json](schedule.json). The serving process runs
the pinned Qwen3.5-9B Q4_K_M artifact through a private local llama.cpp
Unix socket. It receives plain chat requests, no tools. Each first
request contains [the operator manual](../guide.txt) and one of the
[26 requests](tasks.py). It does not see examples, references, response
files, or other tasks. The runner submits the panel in order with four
workers. Their start and finish order may vary.

## Decoding and repair

* Four CPU threads, four concurrent slots and 8,192 tokens per slot.
  Shared model process, no shared chat history. The server may cache
  common prompt prefixes. Maximum 3,600 generated tokens per response
  including up to 2,048 tokens of deliberation. Store only the final
  answer, settings, request hash, token counts, timing and checks.
* Use server defaults for unlisted sampling parameters. Start with seed
  135016 and temperature 0.15. Disable grammar constraints. The parser
  checks instructions, register and memory references, expression sizes
  and control flow. The ELF decoder must agree with the proposal.
* On the 20 positive requests, check a proposed image against two fixed
  input/answer pairs. Require both exact byte strings and successful
  exit. Submit one syntax error or the first failed example for repair.
  Include generic facts about statically unreachable output and the
  meaning of resource or data failures when applicable. No repair code
  is supplied. These diagnostics were motivated by the development
  pilot's unreachable report.
  For each retry send the manual, initial request, most recent answer
  and its feedback. Temperatures are 0.25 and 0.35, seeds 135017 and
  135018. There are at most three attempts total. Stop on the first
  visible pass, clarification, or refusal. No feedback from additional
  tests, even when the accepted candidate is wrong.
* On six negative requests, take the first answer. Require the requested
  decision verbatim after removing whitespace or a plain text fence.
  Do not execute any proposed application for these prompts.
* Save each attempt immediately. An interrupted collection can resume
  unfinished requests. The completion receipt contains the number of
  invocations. Use throughput only if a single invocation finished the
  entire panel. An inference transport failure is an infrastructure
  issue. A truncated answer is a model observation.

## Behavior before reconstruction

Score the first and final answers for each positive request. For
diagnosis, score intermediate answers as well. Invalid answers and
refusals solve zero tasks. For every structurally valid proposal, run
every assigned case from [the input registry](cases.json), including
the two visible tests and the large workload. Set a 10 s process timeout
per case and count unexpected terminations and timeouts as failures.
Compare stdout byte for byte and check exit status. Only a full set of
passes counts as a solved request. Report original requests, rephrasings
and negative decisions separately. An answer that passes the visible
examples but fails any other check remains a failure.

After writing the native results, reconstruct C from every solved
proposal. Recheck its behavior with GCC and TinyCC and compare with a
separate action evaluator on the smaller cases. Save the successful
applications and checks in a directory separate from the coding
assistant's work. Do not give the local model credit for any edits or
separate experiments. Disclose any infrastructure changes, missing
evidence or new experiments separately.

The unit of analysis is the request, with descriptive per-case detail.
One sample per step on one host and one set of author-written tasks
cannot measure arbitrary software comprehension. A new server run can
produce different outputs because sampling, floating-point arithmetic,
prefix caching and batching need not be reproducible. The preserved
responses allow deterministic replay of the byte writer and behavior
checks without language inference.
