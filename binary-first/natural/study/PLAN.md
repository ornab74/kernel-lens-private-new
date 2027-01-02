# Free-form test panel

Use all [26 requests](tasks.py) in the stated order. These are written by
the project author. They are new to the runtime and may resemble problems
in the language model's pretraining data. The first group has 16 distinct
workloads and the second group rephrases four of them. Six more requests
require a refusal or clarification. There are no user studies here.

The development prompts about numeric summaries, channel activity and
parentheses are excluded. Select a local model configuration on those
pilots, then freeze the model identity, decoding settings, guide, software
and test data before scoring. The engine gets only the request and
generic operator documentation. It does not import `study` or have
file-access tools. A separate runner may send feedback on visible
examples. Do not include evaluation examples in the prompt.

Measure unassisted attempt one separately from the final automated
candidate. Use at most two further responses to checks on visible
examples. Keep a candidate that passes those checks even when a hidden
test later fails. Include all assigned inputs in the success criterion.
Characterize incorrect outputs, invalid programs, refusals and timeouts.
Count a response to a negative request only if it has the requested
decision. Report every denominator.

Also have the coding assistant generate programs from the 16 originals
through the same byte writer. Keep these texts outside the generator
and separate from the autonomous results. This assisted track is for
providing usable applications and comparisons. It is not an independent
blind trial. Preserve its initial responses before testing and disclose
any revisions. No application in either track may draw its control flow
from a prewritten implementation in the engine.

For accepted applications check the native ELF first, reconstruct
standalone C from only the file and shared ABI, compile the C with
GCC and TinyCC and check the outputs. Use a separate evaluator on
bounded cases and separate task-specific references (including larger
workloads). Compare performance on the same data with the same
I/O path. Publish the timing schedule separately before measuring.
