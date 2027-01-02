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
