# Searching for small repairs without another language request

This is a separate exploratory experiment. The original study and its
eight-application supplement retain their own first and final answers.
Neither changes if a repair works. The first few responses were already
arriving when the repair idea took shape. We had seen a loop that reads
one byte too far, double consumption of lines, a zero-initialized width
and array declarations in an unsupported notation. We also wrote the
tasks and references. Report this as *development on this panel*,
never as an independent estimate of transfer.

## Question and selection

Can a bounded, deterministic search salvage additional valid Linux
programs from the local model without examples of complete applications?
Which of those programs overfit two visible examples? How much CPU time
and execution does the search use?

* Include every positive request from both collections, including the
  four rephrasings as a separate group. Do not execute the six negative
  requests. Do not modify successful proposals or reverse a clarification
  or refusal. Leave anything rejected by the structural reader rejected.
* Decide whether to search exclusively from the final **visible** status.
  On a failure, start from the local model's saved PROGRAM responses
  for that request, most recent first. Give the search only those responses
  and the same two visible input/expected byte pairs. No task names,
  request, assistant code, applications, detailed hidden results or
  withheld inputs. Never insert tokens copied from example output.
* Look for modest changes to syntax, input consumption, conditionals,
  loop progress, array accesses, type conversions, whitespace and
  output control. Permit both local changes and general corrections for
  repeated mistakes. Enforce fixed limits. Evaluate candidates in the
  bounded action evaluator. Select the first passing candidate in a fixed
  order and require both examples again on the direct Linux image.
  A timeout or discrepancy must fail closed. Preserve proposal ancestry,
  changes, search counts, timing and unsuccessful searches.
* Freeze the implementation separately before collecting the full
  search. Commit selected proposals before scoring them on withheld
  cases. Do not pick a different candidate after seeing hidden failures.
  Record results even if there is no gain.
* Score the resulting candidates on every assigned input, in the same
  way as the native study. Require byte-for-byte and status agreement.
  Recover labelled and structured C only for fully solved additions.
  Compile each with both GCC and TinyCC and test all programs on the
  same inputs. Reuse the fixed timing protocol for those additions and
  compare actual elapsed search work with the cost of the language calls.

The repair code is a proposed patch generator. A passing check is
evidence about the cases exercised, not proof of the intended algorithm.
New user prompts may supply their own visible examples. Cases used to
decide a repair are never independent verification.

## Two decision policies

The search is also useful as a way to stop expensive inference early.
Compare two fixed policies. Both reuse the exact language-model answers.
Search never feeds back into the language model.

1. **After retries** implements the plan above. Search only after a final
   format or example failure. Preserve every answer already passing
   the two examples, even if it later fails.
2. **Before retrying** emulates [the new CLI](ask.py). After each
   failing response search over all answers available so far. Stop at the
   first verified example match, a disagreement, a clarification or a
   refusal. Only consume the next saved model response if search fails.
   An early repair could replace an eventual, better model answer.
   Report losses as well as gains. Count avoided calls, generated tokens
   and the sum of their observed latencies. This counterfactual cannot
   predict latency under a different schedule of concurrent jobs.

Keep separate outcomes for each policy even if they choose identical
programs. Score each distinct searched image per request once. The
original studies provide the unmodified answer scores. All comparisons
use identical test cases. Four early development trials on visible data
passed after a loop-bound edit, a parameter read, notation normalization
and a combined empty-input and double-read repair. These initial
observations are not evidence for generalization. The later answers in
the study can change which paths are selected.

The search takes at most three rounds beyond the seeds. It interleaves
parent proposals and tries up to 720, 1,440 and 720 edits. Select at
most eight parents by descending exact visible case count, then
a byte similarity score with ties resolved by proposal order. A wrong
exit earns zero. On a correct exit, similarity rewards shared prefixes,
suffixes, adjacent-byte overlap and comparable lengths. Only exact
matches can terminate selection successfully. Record hashes for
both inputs and expected outputs. Normalization accepts only a complete
`PROGRAM` through `END`. Each candidate must pass the existing parser,
the interpreter runs at most 12,000 actions per example, and the final
image must pass independent structural decoding and real execution.
