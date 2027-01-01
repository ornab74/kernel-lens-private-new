# Will conditioning on earlier bits prevent invalid encodings?

The [first direct-bit result](results/bit-score.json) was negative. Over 96%
of the four-fragment attempts terminated on a malformed word. Predicting
the signs of 64 correlated bits independently can mix pieces of distinct
valid operations. The joint constrained decision avoided malformed words
by comparing 31 patterns. Can an ordinary neural output layer learn
the dependencies without consulting a list of possible words at prediction
time?

## A masked conditional network

Freeze the earlier relation encoder. It maps the desired behavior,
observed intermediate values and current step to 160 hidden features.
Standardize those activations using only the same training relations.
Fit a second network to predict actual bits in file order, most significant
bit first. Let `z` be that feature vector and `a` the preceding signs
encoded as minus one and plus one. Use the following constraints on hidden
unit `j`, with a fixed degree `m_j`.

$$
h_j=\max\left(0,c_j+W_j z+\sum_{i<m_j} A_{ij}a_i\right),
\qquad
l_k=d_k+\sum_{j:m_j\le k} B_{jk}h_j .
$$

The logit for bit `k` can depend only on earlier bits. Fit all outputs
in parallel with the correct preceding bits during training. During
inference feed back only the model's own predictions. Do not insert
forced bits, search a dictionary, round to the nearest legal word, or
resample. A separate recognizer may reject an entire word or advance
the intermediate relation after the model has produced all 64 bits.
Keep all rejections in the denominator. The per-file ELF and I/O
infrastructure remain constant.

## Predeclared comparison

Publish the weights and evaluation code before selecting fresh functions.
Keep the four-operation set and first six-operation set as diagnostics.
The primary sample consists of 4,096 **additional** distinct six-operation
behaviors, excluding every function attainable in five steps and the
entire [previous six-step sample](BITS.md). Use the same sampling procedure
with the hash prefix `proof-causal-six-v1/`. Use only the first three
fragments predicted by each model, then the same exact suffix search.
Give each method exactly one prefix per function.

The primary comparison is the difference in success fractions between the
causal and independent raw bit decoders. Require a strictly positive lower
endpoint on a 95% paired percentile interval over 10,000 function resamples
for a positive result. Report the total malformed, short, inconsistent
and unsolved attempts. Show comparisons to the original four-head model,
the legal-word choice and the transition-count heuristic separately.
Report the extent to which successes overlap. Verify each exact answer
through a Linux x86-64 process. These results concern one synthetic
function family with a shared arithmetic vocabulary. They cannot quantify
the effect of bit order alone because the new decoder adds parameters.
