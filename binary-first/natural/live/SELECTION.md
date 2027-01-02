# Interactive selection rule

Every request uses the same 9B quantization and local server as the
[batch panel](../study/PROTOCOL.md). Four independent workers will
submit eight fresh prompts. Only the [operator manual](guide.txt) and
the prompt enter the first call. No retrieval, task identifier, reference
interpreter, complete application, test data or other model answer enters
that call. The model is free to select branches, state representation,
iteration order, text operations and reply logic.

Use the unchanged action predictor with the interactive I/O library.
Compare [the transfer record](transfer.json) to the batch model. The
ABI digest changed. Every learned coefficient, the entire startup
sequence, and even the size of the library stayed the same. The reader
requires the new library bytes and the new function addresses.
[prepare.py](prepare.py) rebuilds this one shared dependency with GCC
and binutils. Running `python3 -B -m live` selects the target directory
before loading the ordinary writer, reader or recovery code. Run a
separate process for each ABI.

## Each prompt

1. Request at most two full answers. Use seeds 809317 and 809318 and
   temperatures 0.15 and 0.30. Keep the original response cap of 3,600
   tokens, including up to 2,048 tokens of deliberation. Preserve just
   the final returned text, settings and costs. Stop on a clarification
   or refusal. Neither counts as a working program on a positive case.
2. Parse and emit the unedited answer first. Reject access to unbuffered
   size, absolute byte offsets and token input. Require at least one
   line read. A structurally valid reply faces the two short visible
   sessions. Wait for the exact reply to each command before sending
   the next one, allowing three seconds for a turn. Stop on complete
   success. Do not send hidden feedback.
3. After a failure, try only the single response from that attempt as
   the starting point for local edits. Use the existing normalization
   and semantic edits from the [repair study](../repair/PLAN.md). Filter
   each proposal for the interactive input restrictions. Score the two
   complete example transcripts in the bounded evaluator with at most
   20,000 actions per transcript and 768 actions in each program.
   After the seeds try 360 single edits then 720 second edits. Retain
   the five best parents by the same exact-match and similarity rule.
   Stop on the first full match. Confirm on both real open pipes. If
   the evaluator and native program disagree, stop without releasing
   a file. A syntax normalization and semantic edit are identified
   separately. All such successes are postprocessed.
4. If the first attempt and search both fail, the second request gets
   the original manual, prompt, the first response and a diagnostic
   about the first raw error. Include prefix examples only through the
   failed turn. Repeat selection and stop. Do not change this rule after
   seeing the answers.

Publish the selected cohort before inspecting the withheld scores. Score
every raw answer and every selected repair. Report unedited first-pass
success and selection success separately. Predeclared tasks with no
selection remain in the denominator. The coding assistant is evaluated
separately. A native answer's full correctness gate includes all transcripts
and reply timing semantics. Withhold source recovery from failed answers
in this panel.
