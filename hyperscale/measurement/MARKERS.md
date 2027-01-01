# Do the instruction counters agree on interval boundaries?

This diagnostic follows an [observed rejection](../unseen/ATTEMPTS.md)
on Linux 6.12.122. The tiny control was far too large despite a full
set of 36 intervals and all expected application results. The original
QEMU plugin alternates between starting and stopping a counter whenever a
translated block runs at a particular address in the guest. Another
execution of that address or an omitted event could shift the pairing.
The archived counters alone cannot tell us why the pairing failed.

During development one smoke test on the old Linux 6.12.123 `base`
image exercised the standard jobs and control. Its temporary files
are excluded from this experiment. It informed the implementation,
and it has no role in the evidence counts.

Run four cycles on the restored 6.12.122 **unmodified** reference.
Each cycle includes one fresh guest for each of the four original suites.
Keep every one of the sixteen attempts and their raw streams. Order the
suites within each cycle by fixed hashes and publish the allocation,
emulator, image, plugins, code and runtime digests before starting.
No attempt is eligible for any training or evaluation role in the
prospective experiments.

Keep the original guest, clock, inputs and counter plugin. Add a second
plugin to the same one-vCPU QEMU execution. It uses cumulative counters,
classifies each instruction by its own guest program counter, and logs
both boundaries independently. For each executed block at the marker
address, check the translated instruction bytes against the two instructions
of the lab's own supervisor routine, `nop` and `ret`. Do not read guest
memory, data values or registers. Require a clean terminal record.

The strict check needs exactly two matching marker executions per
interval, increasing cumulative counts, the exact expected ordinal
sequence, successful application checks, and equality between each
difference of cumulative counts and the original reset counter. A
single disagreement disqualifies the attempt. Report the number of
complete agreements, the number of valid original streams and the
number of invalid or incomplete streams. Retain failed runs without
trying to recover an outcome from them.

On every well-formed stream, test the checker against single removed
events, duplicated events, altered code signatures and a one-instruction
count discrepancy in every interval. All such perturbed records must
be rejected. These deterministic checks test whether the recorded
evidence can reveal those particular errors. The two plugins still
share QEMU and its translation and callback system. Agreement cannot
establish absolute accuracy, exclude common errors or diagnose an
earlier rejected measurement. No original score or gate changes.
