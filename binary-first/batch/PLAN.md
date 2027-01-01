# Can one process write 256 standalone programs?

This extends methods 18 and 19 of [the binary-first study](../INNOVATIONS.md).
The [single-program benchmark](../lanes/README.md) showed that creating
and checking a small filter could cost more than running it on a small
input. The [previous factory](../lab/factory.py) generated lookup tables
in batches. Here the objective is to write both arithmetic functions of
each program directly from text and distribute a set of runnable files.

## Compose the two models before serving

Reuse the published [44 phrase examples](../words/examples.txt) and
[19 pairs of arithmetic bodies](../lanes/pairs.txt). Compose the two
bit projections by substitution. Identify columns that are constant or
pass an entire operand byte unchanged. Collapse four consecutive copies
into one broadcast. Require agreement with the two separately fitted
models on every individual command and all legal operand values. Use
only this trained vocabulary. Do not fit on any runtime measurements.

Provide a hand-encoded, freestanding x86-64 Linux writer. Accept 1 to
256 lines of at most 511 ASCII bytes per request, with LF separators
and an optional final LF. Allow no blank lines. Preserve the four-clause
limit of the text writer. Generate one regular USTAR member per line,
with a fixed numeric name, mode 0700, fixed timestamp and no supplied
paths. Each member must be an ordinary Linux executable in exactly the
canonical paired layout. Validate every request before writing any
output. Refuse a malformed batch as a whole, including a bad final
request. Output device errors must fail. The writer never opens files
or runs any of the programs.

## Correctness

Publish the writer, its fitted data and the correctness program before
the main run. Development can use the familiar poster prompt, repeated
requests, fixed operations, the training numbers and boundary cases.
Reserve timing for a separate plan before collecting any results.

1. Exercise all 6,143 successful prompt cases in the published text
   study. These are compatibility checks.
2. Continue the deterministic text composition generator after its first
   4,096 accepted functions. Take 8,192 additional distinct nonconstant
   functions, skipping any matches in the earlier [mask study](../lanes/PLAN.md).
   They have not been used to tune the writer. The vocabulary and the
   signatures of its operands are known.
3. For every case require exact equality with the original two native
   processes, agreement with an independent interpretation of the
   requested response and with the scalar and vector readback. Execute
   each new member on full ramps, the GUI samples and a short tail.
   Validate the whole archive including end markers, member order,
   headers and padding. Check extraction by the system tar utility on
   at least one full 256-member batch. Require a deterministic repeat.
4. Exercise every batch size and moving boundaries. Submit malformed
   examples at the start and end of batches, overlength lines, a 257th
   prompt, non-ASCII bytes and failed output. Keep a record of all
   disagreements. No later change to the old studies is permitted by
   this protocol.

The new experiment concerns executable creation and delivery. It does
not extend the natural language vocabulary or validate a general-purpose
compiler replacement.
