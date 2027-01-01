# Beyond a single pixel

The [counter diagnostic](../../hyperscale/measurement/RECONCILIATION.md)
failed after a text reader and a byte reader handled carriage returns
differently. We already know the reason and have already seen the
16 original logs. Use the incident as a concrete integration test for
a new, stateful binary writer. Keep the prior measurements, protocols
and failures unchanged. This work makes no new kernel-performance claim.

## A model with memory

Learn three deterministic byte-stream transformations from complete
input and output examples. Every input byte can append one output byte
or nothing. A previous emission can never be recalled. No operation
at EOF is allowed.

1. **lines** maps CRLF to one LF, and a lone CR to LF.
2. **spaces** maps each run of spaces and horizontal tabs to one space.
3. **paragraphs** applies lines and keeps at most two consecutive LFs.

Provide an independent transition specification for each. The learner
can query the example oracle on finite byte strings and ask for a
counterexample to a candidate. It receives only the shortest mismatching
word or an agreement verdict from the equivalence oracle. Start with a
single state. Record the witnesses, query counts, learned tables and
canonical access strings for each state. The equivalence oracle is
available because we chose a known finite reference language. It is an
important source of supervision that ordinary logs alone cannot supply.

## Native emission

The x86-64 output should contain a different executable instruction
sequence for each learned machine. It should preserve the state over
all input reads, including a CR in the last position of one buffer
and an LF at the start of another. Only the fixed stream protocol
and bounded comparisons, state assignments, copies, literal emissions
and drops can appear in the file. Decode the executable back to its
finite transition system. Verify the entire byte layout, perform a
second equivalence test and recover human-readable C.

Verify each native output on every reachable state and next byte,
the distinguishing words, all two-byte inputs in a long stream,
buffer boundaries and long runs. Separately compile the recovered C
as an independent check. The mathematical proof applies to the
decoded transitions. Actual I/O, machine encodings and operating-system
behavior also need process tests.

## Integration test

Run the generated **lines** program on every original dual-counter serial
transcript in its own process. Compare all output bytes to the reference
text reader, then repeat the contract comparisons. Preserve the 16
original failures. As a later transfer test, process all accepted
measurement logs of Linux 6.12.100 after scoring and publication. No
candidate data from that study may inform this learner. Record exact
input hashes and the number of recovered values. Count zero new kernel
measurements for this exercise.
