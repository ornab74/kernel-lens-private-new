# Can a small model write instructions it has never seen?

This is a new combination of [methods 2, 5, 10 and 12](../INNOVATIONS.md).
The previous neural generator received 256 requested output values.
Here the input is a short English request in a controlled language.
We want a Linux executable which reads the request and writes another
executable, without obtaining a response table, invoking a source
compiler or starting an interpreter. Test this on ordinary grayscale
brightness, inversion and contrast changes.

## How few numbers can identify a bit field?

Use fixed-length, zero-padded, 64-bit examples of native arithmetic.
In each column independently allow ten hypotheses. A bit is zero,
one, or a copy of one of the eight bits of an unsigned number in the
clause. The model gets the eight features after decimal parsing.
It is never told where the immediate byte belongs in the instruction.

Each labeled example supplies one bit per column. To distinguish ten
hypotheses for one column requires at least four examples, since three
can distinguish at most eight possibilities. Use **85, 102, 120 and
128**. Reading these probes as rows, input bit zero has column signature
1, input bit one has signature 2, and so on to 8. Constant zero and one
have signatures 0 and 15. Four examples therefore suffice within this
model class. With no operand the choice is just between the constants.
The argument concerns a previously unknown column for a single word
with this restricted set of possible dependencies.

Use only the four numbers above as training arguments. The labels are
literal x86-64 arithmetic bytes supplied by an LLM. Infer which words
carry a consistent prediction. Words shared across conflicting commands
are context. An unknown word, a missing or extra argument, or competing
command words in one clause must cause refusal. Use an explicit
`then` between clauses, up to four sequential clauses. Limit input to
511 bytes of ASCII letters, decimal digits and basic whitespace.

## Test before claiming transfer

1. Publish the training examples, fitted coefficients, native writer,
   independent reader and test code before running the full evaluation.
   Smoke tests of training values, one held-out value (37), and invalid
   syntax are allowed for development. Report that exposure separately.
2. Exercise **all 255 arguments** for both saturating addition and
   subtraction and each learned command synonym. Also exercise inversion,
   halving and doubling. Report the two sets of 251 held-out immediates
   separately from the training probes. Include all syntactic failures.
3. Construct 4,096 distinct nonconstant response functions from two to
   four clauses. Require each to use a held-out argument. Exclude all
   single-clause functions and the entire earlier four-step catalogue of
   85,258 functions. Use the first qualifying unique behaviors from a
   SHA-256 counter stream prefixed `proof-words-compositions-v1/`. Run
   all of them. These are composition tests with known vocabulary.
4. Require a byte-exact match between the native and reference writers
   on every accepted input, ability to read back every emitted file and
   agreement of the resulting executable with a separately authored
   arithmetic oracle for all 256 inputs. Include longer buffers, scalar
   tails, malformed input and output error checks. Verify recovered C
   independently for a selection. Count all mismatches.
5. Publish a control that copies the complete instruction word of the
   nearest numeric training example. Compare it with learned bit fields
   on all unique held-out arithmetic instructions. Keep an explicit
   handwritten parameterized rule as a positive control. There is no
   claim that learning is necessary once a person knows the encoding.

Distinct forms of evidence are the number of unseen machine words,
the number of distinct functions, and the number of native runs.
Different paraphrases can describe the same operation. This small
language does not evaluate free-form English, arbitrary code generation
or a model's ability to discover unfamiliar instruction families.
