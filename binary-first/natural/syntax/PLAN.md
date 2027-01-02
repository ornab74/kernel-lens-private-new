# One answer, no example feedback

Some first responses contain useful algorithms in an unsupported spelling.
The measured question is whether a single, application-independent conversion
can accept more correct programs **without another language request or a
single test during selection**. No program is automatically safe to use
just because it parses.

## Scope and chronology

This is a development follow-up. We inspected syntax failures on the
initial 9B primary panel, including two counted loops, discarded values,
word operators, array declarations and double reads. All 16 primary prompts
have been submitted. No primary withheld behavior score has been computed
for this model. Preserve the [earlier study](../study/PROTOCOL.md), the
[two chosen examples](../dialect/PLAN.md), the [edit study](../repair/PLAN.md)
and the [matched first answers](../paired/PLAN.md) without alteration.

Freeze this reader and the evaluation code before sampling any 4B first
answers for the comparison or collecting the eight 9B supplemental
responses. Evaluate all 28 batch application requests for each model.
Keep the 16 primary, four rephrasings and eight multilingual supplement
rows separate. Report rephrasings as repeats, even if some are unseen
at registration. The 4B panel shares the same requests and two model
families may share conventions. No independent population inference.
Decision-only prompts and the separate interactive ABI are out of scope.

## Rules

1. Always take the first answer. The reader receives only answer text.
   On a parseable program keep the exact original bytes. On clarification
   or refusal do nothing. Only on a format failure try one deterministic
   normalization. No partial answers, execution, search, application IDs,
   templates, tests, model weights for the language step or human edits.
   Check the resulting instructions with the ordinary decoder.
2. Record decisions, changed text and hashes before using the full
   suite to score newly admitted candidates. For unchanged originals
   reuse the already published first-answer verdict. Only a program
   matching every assigned check can increase the pass count. A
   translated but wrong program is still a failure. Report that count.
3. Commit the new native verdicts before recovering C. Rebuild each
   successful translation in both forms, with GCC and TinyCC. Recheck
   all assigned tests. Run the [fresh checks](../replication) on every
   successful translation, including all four rebuilds. Report failures
   independently of the original score.
4. After inference, time the additional programs in their own catalog
   with [the 24-round batch protocol](../study/TIMING.md). Report time
   from the original model response separately from the cost of reading
   its notation. Do not attribute this step to the raw language model,
   pool overlapping variants or count any repeated test as new evidence.
