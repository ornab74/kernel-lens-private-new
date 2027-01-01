# Can the learned model write the arithmetic bits itself?

The [first model](PLAN.md) predicted four independent fragment identifiers.
Only 630 of its first attempts worked on the 15,210 reserved responses.
We have seen that score. This follow-up revisits those functions and adds
a prospective experiment on a more difficult population. We will keep all
first-model results. No comparison here isolates a single causal factor.

## One prediction

Use the same 70,048 training functions and canonical recipes. Each step
teaches the model the remaining relation between **current** byte values
and the **desired** outputs. For each observed intermediate intensity
store the required final output. Fill gaps using the preceding defined
value, extending the first defined value to the left. Supply the filled
curve, its signed square-root first differences, a mask distinguishing
measured from filled values and the step position. The model never receives
an assembler mnemonic, source line or fragment identifier as a feature.

One invocation produces 64 real numbers. The target is an actual x86-64
arithmetic fragment padded on the right with zero bytes to eight bytes.
All zero means stop. Every nonempty fragment ends in a nonzero byte. Use
the Bernoulli cross-entropy of these bits and an auxiliary loss for
the joint log likelihood among 31 allowed patterns. If `l` is the
vector of logits and `b` is a permitted 64-bit word, its log likelihood
up to a shared additive constant is

$$
s(b)=\sum_{j=1}^{64} b_j l_j .
$$

We will test two distinct output rules on the same weights.

1. **Raw.** Take the sign of each logit, pack bits in file order and strip
   only the trailing padding. Reject malformed words. Never round them to
   a valid operation. Stop also on a prefix that irrevocably merges
   inputs requiring distinct outputs. Use the emitted bytes for the next
   step. No enumeration, mutation, suffix solver or table fallback.
2. **Constrained.** Take the highest-scoring permitted pattern. Otherwise
   use the same procedure. This may correct invalid bytes or replace
   a valid prediction with a different one during decoding.

Test a maximum of four steps on the original reserved responses. The
primary diagnostic is the fraction with an exact 256-byte response on
one raw attempt. Report malformed words, short outputs, incompatible
prefixes and incorrect completed bodies as misses. Keep all attempts in
the denominator. Recheck all 256 inputs and run all exact successes
through a native process. Only a recognized body with an independent
expected response may enter an executable. The stream loop, ELF header
and calling convention are fixed. The predictions concern the variable
machine instructions inside the loop's pixel function.

## Future functions

Freeze the new network before drawing the next sample. Select the first
4,096 unique behaviors of length six that cannot be represented in five
or fewer fragments. For counter `i` starting at zero, hash the UTF-8
string `proof-bits-six-v1/` followed by decimal `i` with SHA-256. Take
the first six bytes below 240, reducing each modulo 30. Skip short
digests. Exclude every member of the catalogue through five, including
all aliases. This samples compositions conditional on a new behavior.
It is not uniform over equivalence classes.

For each case give a method **one** attempt to write the first three
fragments. Compare the raw and constrained decoders with the first
three choices of the original independent-head model and the first
prefix in short-code order that preserves all required transitions.
Run the identical exact three-step suffix search for each surviving
prefix. Do not backtrack on the prefix. Count the successes over all
4,096 per method. Our primary prospective test asks whether raw bits
produce a higher success fraction than the old model. Include paired
win and loss counts and a 95% percentile interval over 10,000 resamples
of whole functions for the difference. Check every successful native
program on the entire domain and a stream crossing a buffer boundary.

These are functional correctness and search experiments. They do not
establish elapsed time improvements, general program synthesis, the
removal of existing runtime build costs or LLM accuracy on unseen code.
