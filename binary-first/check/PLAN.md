# Can a batch of generated programs be checked before running them?

The [batch trial](../batch/README.md#what-gets-faster) identified a large
gap between generating 256 executable files and completing the individual
file and process checks. Here we ask which parts of the latter can be
checked together by a second, independently specified Linux program.
This extends methods 2, 6, 18 and 19 of [the study](../INNOVATIONS.md).

## The contract

Input is a list of **one complete expected response per program** in
the order of the requests, followed by the original writer's archive.
Each response has 256 bytes, indexed by input brightness. The number
of programs, from 1 to 256, follows from the total length. The checker
has to recognize the exact archive, including order, headers, mode,
size, padding and end markers. Every file must have the fixed vector
layout. Require the same operation sequence in the packed loop and the
scalar tail. Admit only one to four operations, with the five original
arithmetic families and numeric arguments from 1 to 255.

Map those operations independently to their complete responses and
compose them in file order. Accept if and only if every position of
every resulting curve equals its requested value. Synonyms and different
programs with equal semantics may pass. Never execute input bytes.
The checker should read from standard input and report only an exit
status. Write it directly as Linux x86-64 bytes. Use no learned model,
training or instructions from the generator to decide the desired
result. Give a separate implementation using the original Python
readback as a control.

This is a finite-domain test under a fixed interpretation of a few
trusted instructions and a shared loop. The reference curves carry
the specification. If they are wrong, the check answers the wrong
question. The test alone cannot establish correct loading, system
calls, installed file contents, host behavior or agreement with an
unstated human goal.

## Correctness

Publish this plan first, then the checker and validation program, then
the results. Use the known examples and training arguments in development.

1. Check all 513 legal individual operations. Run the trusted writer's
   corresponding standalone scalar filters on every value. For the
   packed filters put every possible 16-bit neighboring pair at every
   aligned word position within a 16-byte vector. Vary the other
   positions. Check outputs against the independent arithmetic oracle.
2. Check the previously published 14,335 text requests. Generate 8,192
   more distinct nonconstant curves, omitting all earlier batch curves,
   the catalog of depth four and the 4,096 mask cases. Use SHA-256 of
   `proof-check-v1/` and a decimal counter, 2 to 4 commands, known
   vocabulary and the full legal operand range. Record the exact
   procedure in code before running this sample. These combinations
   exercise the existing language, not new primitive operations.
3. For every new request require agreement of both checkers and
   execution of the actual member on a full ramp, its reverse and
   additional data with a short tail. Test all batch lengths. Substitute
   a different response, including a one-position error. Test wrong
   member order and invalid bodies at the beginning and end.
4. In one familiar single-filter fixture, change each bit of the entire
   message in turn. Cross-check the decisions with the other reader.
   Include truncations, surplus input, unknown operations, altered
   framing and invalid reads. Record every disagreement. Do not infer
   that every possible change must be rejected. Another valid artifact
   with the same behavior satisfies the specification.

## Timing

Freeze all timing code before collecting measurements. Use the 32 new
groups of 256, five randomized rounds and a single pinned logical CPU
with no QEMU system guest. Prepare independent expectations and warm
each method on the earlier examples outside the clock. Keep the writer,
input, output archive and requested functions fixed within a group.
Start the timer before feeding the text to the writer. Count receipt
of the entire archive. End with one of the following checks.

| Method | Endpoint |
|---|---|
| Python | Validate all in-memory files and responses with the resident reference implementation |
| Native | Check all in-memory files and responses in one new native process, including input transfer and exit |
| Live | Complete the native check, write all files in a memory-backed directory, read them back, run them individually and check all outputs |

The only primary contrast is Python time divided by native time. Take
the median paired ratio over rounds within each group and then over
the 32 groups. Draw 40,000 paired resamples of whole groups, with
replacement, and use the central 95% percentile interval. Require
a lower endpoint above 1.10 to call the improvement material. Publish
all measurements even if the native method loses. Compare the live
endpoint descriptively. It provides additional evidence and changes
the work. Also report a single-request comparison on the first member
of every group to expose startup costs. Recompute identities and
summaries from the saved data.

The measurements exclude training, expectation preparation, disk
durability and transport to the end user. No throughput estimate
here applies to arbitrary code, a different validation contract or
Linux kernel builds.
