# Can the next program be learned from two binaries?

The [first timing experiments](../lab/SPEED.md) found that a directly
generated scalar filter could take longer to run than to create. We
have seen those results. The largest measured throughput advantage
used 16 adjacent pixels at a time in a resident Python implementation.
This follow-up asks whether a tiny native writer can reproduce that
kind of transformation from an existing scalar filter, and how much
input is needed for its extra cost to pay off.

## A bounded transduction

Use only the exact static grayscale file format in this repository.
The input must have the original ELF layout, stream loop, entry point,
prologue and return. Allow zero to four fragments from seven families.
They are inversion, doubling, halving, saturating addition, saturating
subtraction, clear by mask and set by mask. The last four each have
one unsigned byte of data. No jumps, external calls or unrecognized
instructions can be supplied. Reject every other format without output.
The writer never launches the input or its output.

Use **19 paired arithmetic bodies**, each provided as literal bytes by
an LLM. One example suffices for a fixed family. Use four examples per
variable family. Choose the same four distinguishing probes as in
[Word Writer](../words/PLAN.md). Only a family ID and paired byte
strings may enter the learner. Infer the position of variation in the
scalar, then infer a separate constant or copy function for each bit
of the vector implementation. A bit can appear more than once.
The fixed file layout, input validation and outer stream protocol
are supplied ahead of time. The final writer and the files it emits
must run without any external program, interpreter or library.

## Tests

Publish examples, learner, fitted model, writer and verification code
before the main process test. Development checks can use the 19
examples, the identity, the existing `add 37` example and malformed
files. Keep the prior results and reader intact.

1. Test all **1,027** possible fragments including all 256 operands
   per variable family. For each, exercise every ordered pair of
   neighboring input bytes as a real Linux process test. Append an
   odd tail. This catches accidental leakage between the two bytes
   of the same 16-bit word. Vary file and read boundaries separately.
2. Reuse all **15,210** previous four-step held-out functions via the
   existing exact writer. Also generate inputs with the actual native
   text writer for all **6,143** of its successful prompt cases. Report
   them as compatibility checks. Do not count these repeats as new
   functions.
3. Construct **4,096** new nonconstant, two-to-four-operation behaviors.
   Require a bit mask outside the eleven conventional masks
   in the earlier vocabulary. Exclude all single operations, all
   85,258 earlier arithmetic functions, all text test functions and
   all earlier selected five- and six-step challenges. Take first
   qualifying distinct responses from a SHA-256 counter stream starting
   at zero with prefix `proof-lanes-compositions-v1/`. Include at least
   one new mask even when part of its effect is later erased.
4. Compare every file with the independent reader, the learned
   reference and the requested 256-value response. Run the emitted
   executable separately. Compile a sample of the recovered scalar
   and intrinsic source as another check. Keep all discrepancies.
   Include malformed headers, lengths, instruction bodies and tails,
   wrong program kinds, unsupported input and output errors.

This isolates a question about representing a vector implementation.
It does not test discovery of new algorithms or general lifting of
unrelated applications. The paired programs, family partition and
possible bit functions are strong prior knowledge. Register the timing
comparison separately before collecting any new elapsed-time data.
