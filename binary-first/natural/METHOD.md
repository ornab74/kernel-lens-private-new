# What the two models actually do

A request such as “Group jobs by month, then report only months with a
negative balance” leaves much of the program unspecified. Where should
a key be stored? In what order should records be read? When can we print
a result? These decisions are very different from deciding which bytes
will write a 64-bit value to a particular stack slot.

We let a language model choose the data flow and control flow in a small
machine with a fixed vocabulary. We let a separate supervised model
predict variable-length strings of machine code. The code has no
interpreter dispatch loop or embedded high-level description.
It really branches between addresses, calls a shared set of routines
and reads and writes native memory. The vocabulary and execution limits
are engineered. The model cannot invent a new instruction outside that
vocabulary.

## One request, two predictions

Suppose `x` is the request and `a` the answer. The local model samples a
text sequence with an instruction manual as its system message.

$$
p(a \mid x) = \prod_{t=1}^{T} p(a_t \mid x, a_1, \ldots, a_{t-1}).
$$

There are no complete sample programs, nearest-neighbor lookups or
per-application entry points. See [the actual manual](guide.txt),
[client](local.py) and [request collection](study/collect.py). The server
has no tools. It never gets to run a command or access a test directory.
A separate checker can send feedback about at most one failing visible
example in the next chat request.

The answer is either a clarification, a refusal, or a sequence of
operations. For example, the following fragment updates a count at a
computed location.

```text
counts[part(row, "\t", 0)] = counts[part(row, "\t", 0)] + 1
```

[blocks.py](blocks.py) orders nested operations from left to right and
resolves loops, short-circuit conditions, breaks and branches. It never
uses Python `eval`. [program.py](program.py) assigns identifiers to
integers, strings, variables, tables and branch targets. This is a
restricted intermediate language. The parser, layout calculation and
validation do real compiler-like work. We avoid calling an external
compiler, assembler or linker to turn a model answer into an application.

The second model receives only typed actions, abstract slots and target
locations. It has no knowledge of the user's language, task, reference
solution or examples. It predicts both code sizes and bytes. Calling it
a general-purpose language model producing raw hex would misdescribe the
experiment.

## From one instruction to a whole action

The [first byte model](predict.py) uses an instruction family, a one-hot
selector and the operand bits. [Its fit](fit.json) used 3,160 examples
and matched 13,471 disjoint operand examples from GNU assembler. A
[hand-written selector](writer.py) chooses the instructions for each
action. This version provides a reproducible baseline.

For the [second experiment](BLOCK_PLAN.md), the question is whether we
can learn the effect of changing a typed operand **without giving the
learner instruction boundaries**. We synthesize isolated actions for the
teacher using the reference selector and GNU assembler. The fitting
routine only sees concatenated action bytes and controlled input
changes. It knows the ABI and which input was changed.

Consider a three-input action. Holding the first and last inputs fixed,
we vary the middle one across slots, numbers and literal references. Let
the resulting byte strings be $y_1,\ldots,y_m$. Find the longest common
prefix $P$ and suffix $S$. Under the hypothesis of an independently
encoded, contiguous operand, the middle strings $z_i$ carry its effect.

$$
y_i = P \,\Vert\, z_i \,\Vert\, S .
$$

This is a hypothesis about a deliberately simple instruction selection
policy. Interdependent encodings, variable register allocations and
length-dependent branch optimizations could violate it. To make accidental
coincidences at the boundaries less likely we vary the operand type as
well as its value. We repeat the experiment at all three positions.
For the destination, we compare two same-displacement single-argument
calls with and without a stored result. We learn the remaining left
and right byte strings for each action after removing these factors.
A branch without an input is aligned by the conditional branch's shared
fuel-check width.

For each factor $f$ the features consist of a constant and the bits of a
single operand $v$. Signed inputs use their two's-complement bits. Slots
include the ABI reservation of 16 entries. The target begins with a
length, followed by byte values.

$$
X_{ij} =
\begin{cases}
1 & j = 0, \\
\left\lfloor v_i / 2^{j-1} \right\rfloor \bmod 2 & j > 0 .
\end{cases}
$$

$$
\widehat W_f = \arg\min_W \sum_{i,k}
\left(Y_{ik} - \sum_j X_{ij} W_{jk}\right)^2 .
$$

NumPy computes least squares. We round to integers and require full
column rank and exact reconstruction of every training label. If all
observations agree a single intercept suffices. The length must be
independent of the numeric bits within each factor. For repeated use,
[direct.py](direct.py) groups the learned coefficients into eight-bit
lookups. The learned response is still affine in the original bits.
There is no learned ability to extrapolate arbitrary machine semantics
from a few examples. Many constant bytes are effectively memorized.

A complete action consists of its learned left residual, an ordered
sequence of zero to three predicted argument factors, its learned right
residual and an optional learned destination. $L$, $A$, $R$ and $D$
denote these factors and $\Vert$ denotes byte concatenation.

$$
B_i = L_{o_i}(g_i)
 \,\Vert\, A_{1,t_1}(x_1) \,\Vert\, \cdots
 \,\Vert\, A_{k,t_k}(x_k)
 \,\Vert\, R_{o_i}(r_i) \,\Vert\, D(d_i).
$$

The model learns which residuals vary with the fuel and target
displacements. First accumulate predicted sizes to locate each action.
At the second pass, $g_i$ and $r_i$ are signed offsets to the limit
routine and a branch destination or service respectively, measured from
the end of the appropriate predicted interval. This address arithmetic
is deterministic. It is essential for correct relocation.

$$
p_{i+1} = p_i + |B_i|, \qquad
r_i = p_{\mathrm{target}} - p_{\mathrm{after\ interval}} .
$$

The startup bytes are a fixed 21-byte ABI constant. [elf.py](elf.py)
packs the ELF header, data, executable application text, a separate
5,122-byte executable support library and zero-filled non-executable
state. Padding and shared support often take more space than the
generated program. The [service implementation](lib/runtime.c) was
built once with GCC and binutils. It handles such things as input,
checked table access and decimal formatting. The support code has no
application dispatcher. [build_lib.py](build_lib.py) reproduces it.

## Three independent checks on the byte claim

1. **Isolated observations.** The [second fit](interval-fit.json) used
   4,462 observations with 3,730 distinct effective inputs. Training
   touched 49 operation and operand-type signatures. All 15,021 distinct
   held-out observations matched GNU assembler, including 12,672
   observations from 264 signatures absent at fit time. The operation
   names and primitive types themselves are known. No task programs are
   included in either fit.
2. **Symbolic comparison.** [certify.py](certify.py) computes coefficient
   vectors for every byte position in both models across all 313 possible
   type signatures of the 43 actions. It checks the width, range, role of
   each bit, coefficient values and the ends of relative references.
   [The comparison](certificate.json) covers 9,015 byte positions and
   30,391 nonzero operand terms. Equal affine coefficients imply equal
   byte expressions over those coordinates. This argument relies on the
   feature definitions, shared ABI and assumed concatenation order. It
   cannot establish correctness of either compiler, the service library,
   the predictor implementation, or the requested application.
3. **Native decoding.** The [reader](reader.py) imports neither predictor.
   It checks the ELF layout and service identity, then independently
   recognizes instruction encodings, register use, control-flow targets
   and fuel checks. It rejects unexpected instructions and requires each
   action to be valid. Before running a generated image the [checker](check.py)
   compares this decoded plan to the entire proposed plan. Every accepted
   program must satisfy this test, regardless of model confidence.

The strongest useful empirical check comes after encoding. We execute
the file, compare against independently written task references, recover
a standalone C translation unit and check it with two separate compilers.
A perfect round trip can implement the wrong request. For that reason,
the [behavior protocol](study/PROTOCOL.md) counts failures against the
request even when the encoders agree.

## What can be recovered

The [source reader](recover.py) gets the raw ELF file. It knows the format,
ABI and corresponding support implementation. It reads the actual literal
pool and program instructions. It infers labels from branch destinations
and reconstructs signed comparisons, explicit unsigned wraparound,
service calls, slot accesses and control flow. It emits C with no imports
from this repository, suitable for compiling on Linux x86-64. It cannot
infer original names, comments, prose, provenance or why an algorithm
was chosen. Only the shared service library is supplied as source at
recovery time. The generated file includes the library so it can travel
alone. An ordinary ELF outside this narrow family is rejected.
