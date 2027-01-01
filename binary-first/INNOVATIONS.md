# Twenty ways to write a program before its source exists

**A working experiment in direct machine-code generation on Linux**

Start with a question a reader can check on a laptop. Given a desired
input-output relationship, can a neural network predict the actual bits
of a working program, with no source generator, compiler, assembler,
linker or Python interpreter running between the specification and the
executable?

Our smallest complete demonstration uses two Linux processes. The first
is a 1,487,872-byte executable called [proof-brain](lab/proof-brain). Its
input is a requested brightness curve. It predicts successive bits,
validates them, and writes a second, much smaller executable. The second
process transforms pixels. An optional reader reconstructs C **after**
both programs have run.

```sh
cd binary-first/lab
./proof-brain < example/response.u8 > my-filter &&
  cmp my-filter example/predicted &&
  chmod +x my-filter
```

Use a fresh directory for generated files and a trusted copy of the
repository on Linux x86-64. This example was selected for success. The
full result is **6,129 correct programs in 15,210 independent requests**
to the neural executable. The other 9,081 received a refusal. For the
same 15,210 requests, [proof-join](lab/proof-join) found **15,210 exact
arithmetic programs** by combining small known building blocks. Those
two numbers answer different questions. The first measures the learned
writer's coverage. The second establishes what an exact method can do
for this particular problem.

[Start from a text prompt](words/README.md) · [Inspect the predicted bits](studio/Bit-Writer.html) · [Draw a new curve](studio/README.md) · [Run the native tests](lab/README.md) ·
[See the GUI](README.md) · [Inspect a predicted program](lab/example/README.md)
· [Compare creation costs](lab/SPEED.md) · [Learn a faster loop](lanes/README.md)

## What makes this a fair place to start?

In the first task the input to a generated program is a stream of
unsigned bytes. The output must have the same length. The value at each
position depends only on the byte at that position. The desired function
is a 256-byte vector. Define

$$
D=\{0,1,\ldots,255\},\qquad F:D\rightarrow D .
$$

One exhaustive experiment tells us what a proposed pixel function does
on its entire domain. Every fragment also has a concrete native encoding.
This makes it possible to compare a learned guess, an exact solution and
the observed output of a real executable without an LLM judging its
own work. The host loop still needs separate file, stream and boundary
tests. Stateful applications need richer specifications.

The ideas below are implemented techniques and their experimental
combinations. They draw on earlier work in direct code emission, program
synthesis, superoptimization, active learning, masked neural networks
and partial evaluation. We make no claim to have invented those fields
or established priority for twenty new algorithms.

## I. Give the language model a concrete target

### 1. Make the entire file the answer

The LLM wrote the [complete hexadecimal transcript](lab/hello-proof.hex)
of a [226-byte Linux program](lab/hello-proof-native). That includes the
loader's description of the executable, the entry instructions, the
message and the exit path. Turning pairs of digits into bytes is enough
to reproduce it. The kernel loads those bytes directly.

```sh
./hello-proof-native
```

It prints `hello proof` and exits. This is the smallest control in the
project. It isolates the file-format question from the harder question
of how to infer correct program behavior.

### 2. Ask for two independent deliverables, bytes and an oracle

In [twenty examples](lab/direct.py) an LLM supplied the arithmetic
instruction bytes explicitly and a separate numerical expression for
the expected output. The expression never enters code generation.
The evaluator checks the bytes' meaning on all 256 levels and refuses
an unrecognized encoding. For a brightness threshold of 80, for example,
the independent oracle is `255 if x >= 80 else 0`. A literal body must
implement that rule, including the transition at 79 and 80.

All twenty ran as independent processes. The tests checked **8,832,860
output bytes**, including the observed raster of the GUI. Agreement can
still miss a shared misunderstanding of the requested effect. A
specification written independently by the user would be stronger.

### 3. Represent an application as native calls to a stable runtime

The [desktop writer](native.py) encodes a small interface to a real
CustomTkinter runtime. The variant-specific `.proofui` section is 150
bytes and contains three calls. Addresses and arguments follow the
native ABI. The runtime owns font rendering, the event loop and widget
implementation. A change to the title or widget can reuse that runtime.

This avoids a per-window source build. The GUI still depends on CPython,
Tk, glibc and existing libraries. It is a useful comparison with the
freestanding pixel experiment.

### 4. Give one artifact two entry points

The desktop executable is also a Python ZIP application. Linux enters
the native program through the front of the file. Python finds the
packaged modules through the ZIP directory. The fallback decodes the
same native widget calls. This lets one artifact support a native
demonstration and a more portable recovery and inspection workflow.

The shared package remains identical across variants. Reusing one
runtime can save build work while copying the whole package into every
variant can still cost storage and distribution bandwidth.

### 5. Separate intent inference from literal content

The [prompt engine](engine.py) learns two small classifiers from 64
phrases. Character and word features select a widget and palette.
Quoted strings travel separately. In `Show "a blue clock" in mint` the
quoted words are the message, even though they could also be commands.
The architecture confines the learned decision to known operations
and treats user text as data.

The present application knows three widget types and five palettes.
An unknown request can be misclassified. Training a classifier on this
small set does not demonstrate open-ended text-to-application ability.

### 6. Reconstruct source from the emitted artifact

The [desktop decoder](native.py) reads the operands, reconstructs the
widget calls and demands the same 16 KiB native prefix after regeneration.
The [filter reader](lab/raster.py) identifies a complete recognized
executable, decodes the arithmetic or table, and emits a readable C
function. This gives a reviewer something editable after the executable
already works.

GUI round trips cover 480 combinations. The filter regression suite
compiles the recovered C for the twenty literal examples and their
table forms, then compares all 256 outputs. That independent check uses
GCC. Routine direct generation does not. Recovery is limited to our
formats and does not recover arbitrary developer names or comments.

## II. Learn to write the variable bytes

### 7. Split data by behavior, including every alias

[Thirty fragments](lab/pixels.py) can form 837,931 sequences through
length four. Only **85,258** produce distinct responses. If sequences
were distributed at random, two syntactically different programs with
the same function could land on opposite sides of a train/test split.

For each sequence `p` compute its vector `F(p)`. Keep one representative
per vector, preferring fewer operations, then fewer bytes, then byte
order. Equal behavior is preserved under extension. The catalogue can
therefore drop 752,673 redundant sequences without losing any reachable
function. A hash of each complete response assigns the test split among
functions that first require four fragments.

### 8. Predict native fragments from response shape

The [first network](lab/learn.py) learns from 70,048 functions. It sees
the response and a transformed first difference. Flat segments indicate
clipping or quantization. Changes in direction and jump size help identify
the arithmetic. Four output heads predict fragment distributions in
parallel, including STOP.

The [frozen test](lab/results/accuracy.json) recovered 630 functions
on the first proposal, 5,537 within sixteen and 9,777 within sixty-four.
The four-head prediction alone is weak. Retaining several hypotheses
helps, provided every one is checked.

### 9. Change coordinates after each predicted instruction

Suppose a prefix `p` already exists. If it collapses two inputs, the
remaining instructions can never distinguish them. The target must obey

$$
p(i)=p(j)\quad\Longrightarrow\quad F(i)=F(j).
$$

The [relation encoder](lab/bits.py) indexes the remaining problem by
the **current** value `p(i)`. It stores the final requested value `F(i)`
at that position. A mask distinguishes observed intensities from filled
gaps. An inconsistent relation stops the attempt. The training corpus
contains 279,523 such intermediate states. This connects the execution
field idea to an exact and unusually small instance of inverse inference.

### 10. Treat actual bits as model outputs

The next network emits 64 logits at a time. Each training label is an
actual fragment padded on the right to eight bytes. Padding can be
removed unambiguously. The first experiment chose every bit's sign
independently. A second decision rule used the same logits to select
the most likely valid word.

The [first result](lab/results/bit-score.json) was a useful failure.
Independent signs produced 14,705 malformed attempts and only 372
exact four-fragment programs. Constraining whole words gave 3,532
exact programs. The mechanism matters. Good estimates of individual
bits can combine into a word that was never in the language.

### 11. Let every new bit depend on the earlier bits

The [causal decoder](lab/causal.py) retains the frozen relation encoder
and adds a masked neural layer. Each next bit depends on the hidden
features and already generated bits. During prediction no list of
legal next bits is consulted. An independent recognizer examines
the completed word. For the same four-step diagnostic population,
malformed attempts fell from 14,705 to **108**, with **6,129** exact
programs. The second model adds parameters, so that difference cannot
be attributed to causal order alone.

For a prospective test we excluded all 616,367 functions reachable in
five or fewer operations and all 4,096 functions in the earlier six-step
study. On 4,096 fresh cases each method supplied **one three-operation
prefix** to the same exact suffix solver.

| Prefix method | Exact completions | Fraction |
|---|---:|---:|
| Independent raw bits | 83 | 2.03% |
| Original four-head model | 773 | 18.87% |
| Fewest extra transitions | 1,060 | 25.88% |
| Highest-scoring valid word | 1,073 | 26.20% |
| Causal raw bits | 1,379 | 33.67% |

The [primary difference](lab/results/causal-score.json) was +31.64
percentage points against independent bits. A paired bootstrap over
these functions gave a 95% interval of +30.22 to +33.06 points.
The causal method improved on the rule by 7.79 points, yet the rule
alone solved 532 cases that the causal method missed. That is a
reason to keep both methods available.

### 12. Encode the neural inference program directly, too

The [standalone writer](lab/brain.py) contains a 1,084-byte region of
hand-encoded x86-64 instructions. The file also carries weights, feature
constants, reference tables and a fixed output prefix. The instructions
construct the partial relation, evaluate dense layers with SSE2,
generate the conditional bits and validate each word. The program uses
only read, write and exit system calls.

In [15,210 generator processes](lab/results/brain.json), the decisions
and every accepted file matched the Python reference. Every one of
the 6,129 resulting programs then ran, producing 51,747,147 checked
bytes. The network predicts only the inner arithmetic. The LLM
authored the surrounding machine code. No training or runtime library
is needed on a target machine running the supplied writer.

Save [Bit Writer](studio/Bit-Writer.html) and open it locally. The browser
reads the model matrices from the actual embedded Linux file. You can
inspect the predicted bits, change the specification and compare the
downloaded result with one generated by the Linux executable.

## III. Spend less work reaching a correct answer

### 13. Repair one codeword before abandoning the whole proposal

The [local repair test](lab/reason.py) changes one fragment at a time,
without an oracle telling it which position is wrong. For the original
four-head model this recovered 5,856 additional functions beyond its
630 initial successes. Another 8,724 remained unsolved. The added
solutions are search results and must be charged as such.

### 14. Run the behavioral relation backward

Split an answer into a prefix `p` and a suffix `s`. For every input-output
pair `u,v`, store the suffixes satisfying `s(u)=v` as an integer bit set.
When a candidate fails at input `i`, every suffix inconsistent with
`s(p(i))=F(i)` can be removed together. The failing suffix is guaranteed
to leave the set.

The [backward search](lab/BACKWARD.md) checked an average of 319.76
complete proposals in short-code order. Prioritizing prefixes with the
first two neural heads reduced this to **7.46** on the same population.
This is a 42.9-fold reduction in candidate comparisons. The inference
and indexing costs still have to be paid.

### 15. Use a frozen model beyond its output length

The [five-step test](lab/DEPTH.md) asked for functions absent from the
entire four-step catalogue. We kept the four-position network and
enlarged only the suffix search to 8,758 functions. All 4,096 tasks
had exact completions and ran as native programs. Mean comparisons
were 11.20 in learned order, 113.71 using transition counts and 369.88
in short-code order. The rule still beat the neural order on 948 tasks.
The [paired results](lab/results/depth.json) preserve every count.

### 16. Choose the next observation by how much ambiguity it removes

For a separate experiment, let an unknown function be a member of a
known catalogue. At each input `x`, split the remaining functions into
buckets by output. If each is equally likely, the expected number
remaining after a query is

$$
E[N'\mid x]=\frac{\sum_v n_{x,v}^2}{N}.
$$

The [adaptive probe](lab/reason.py) first chose level 117. On 64
selected cases it needed 4.19 queries on average, compared with 26.89
for a fixed spreading order and 147.67 for a sequential sweep. Every
identified candidate was still checked on all 256 values. This result
depends on the complete library containing the answer.

### 17. Turn informative probes into a native join

The [five-probe writer](lab/JOIN.md) uses 637 prefixes and 637 suffixes.
For each prefix it checks the size of five possible suffix buckets
and starts from the smallest. A bucket of size zero rules out the
entire prefix. A candidate in the selected bucket still needs to match
the full response.

The entire generator is a 650,016-byte ELF. It found arithmetic
solutions on all 15,210 held-out functions, without using the responses
as cached answers. It has its own value as a strong non-neural baseline.
The first exact composition may have more bytes than another answer.
The [extended run](lab/results/join.json) checked all 85,258 distinct
arithmetic functions and 4,352 cases requiring a data table. It compared
756,577,230 output bytes across the 89,610 resulting filter processes.

## IV. Reuse a proven behavior

### 18. Emit scalar and sixteen-lane implementations from the same behavior

The [vector writer](lab/raster.py) translates a recognized sequence to
SSE2 operations. A subtle example is halving. A word shift alone could
transfer one byte's low bit to the adjacent byte. Clearing each low bit
before the shift removes that dependency. A scalar tail handles every
partial vector. The [native validation](lab/results/native.json) ran
45,630 scalar, vector and table programs, with separate boundary runs
and a real raster. It checked 431,652,330 output bytes. Correctness and
throughput are separate outcomes.

Can a writer **learn the change directly from pairs of binaries**?
I gave [the second writer](lanes/README.md) 19 pairs of scalar and
vector arithmetic byte strings. It learned which part of the input
varied and predicted where each bit goes in the replacement. Changing
`add 37` to `add 165` flips one bit in a scalar program. In the
vector program that change has five locations, one in the tail and
four in the packed constant. You can verify every position using
[the runnable example](lanes/demo.sh) and [test](lanes/test_lanes.py).

This 7,072-byte writer accepted the outputs of the earlier text and
curve experiments and handled 4,096 additional functions. In all,
26,476 accepted requests matched the requested behavior. It recognizes
two small arithmetic layouts through a separate reader. The writer
itself takes only the scalar layout. This makes a deliberately small,
testable example of going from one binary to an improved version,
then recovering the source for review.

### 19. Generate data-specialized programs in batches and across architectures

Any function on a byte can be stored in 256 bytes. The [native
factory](lab/factory.py) writes multiple complete programs in one
process, changing only a non-executable page. This is also a way to
move behavior across instruction sets. The [retargeter](lab/portable.py)
recognizes the source behavior and writes a fixed Linux loop for
x86-64, ARM64 or RISC-V 64.

Both foreign architectures ran all 15,210 held-out responses under
QEMU user-mode emulation. We checked 163,975,502 output bytes across
[30,420 processes](lab/results/portability.json). These runs exercise
instruction semantics under emulation. They provide no physical-device
performance result.

The [arithmetic batch writer](batch/README.md) composes the prompt and
vector bit models by substituting the selectors in one into the other.
It learns which positions can be emitted together. One call produces
up to 256 standalone arithmetic programs as a standard tar file. The
writer is 8,452 bytes and opens no files of its own. In a separate
check, all 14,335 programs matched the earlier two-process path, with
12,801 distinct functions and 6,217,476,545 matching output bytes.

### 20. Compose two finished binaries without reopening either source tree

The [fusion operator](lab/proof.py) extracts two complete tone
functions and computes `H(i)=G(F(i))`. If both recognized operation
lists fit the budget, it joins them directly. Otherwise it solves
the composed relation again and can fall back to a table. The result
needs one stream pass and no intermediate image between processes.
Order matters. Darkening before clipping can give a different result
from clipping before darkening.

[Proof Studio](studio/README.md) makes the behavioral interface tangible.
Draw a curve, inspect the candidate counts, download an executable and
its test files, then expand the recovered C. Browser inference uses the
four-head model with exact search. The standalone causal experiment is
a separate program.

## Can we skip the response table and begin with a sentence?

Combining methods 2, 5, 10 and 12 led to [a second kind of bit
prediction](words/README.md). The input is a short request such as
`halve the brightness then add 37 then invert`. A 7,296-byte native
writer produces the [complete 525-byte executable](words/example-filter).
An optional reader recovers [this C function](words/pixel.c).
Try [Word Writer](studio/Word-Writer.html) offline. Switching the
128 bit changes `add 37` to `add 165`. The two executables differ
in exactly that bit at byte 517.

The learner was given 44 phrases paired with arithmetic bytes. Only
four different numeric operands appeared. The examples were designed
so that every operand bit followed a different pattern across the four
rows. Each output bit could be explained as a copy of an input bit or
as a constant. The resulting model predicted all **502 instruction
words** for the remaining 251 operands in two instruction families.
We had tried 37 during development. Excluding it leaves 500 successes
on 500 words. The handwritten parameterized rule was just as accurate.

The writer also made 4,096 distinct new compositions, each checked
in its own Linux process on every input value. All command words were
known and arithmetic had fixed semantics. This is a controlled language
with learned bit fields. The earlier neural experiment has a different
input and measures a different ability.

## What changes when the program has memory?

The [stream experiment](streams/README.md) applies the observation
and counterexample ideas to a concrete issue in the Linux study. Two
line readers interpreted the same bytes differently. A one-state
candidate failed on the shortest distinguishing input, CR followed
by LF. The learner split that state, emitted a 634-byte executable,
decoded it and checked all reachable state pairs against a separate
reference specification.

The new file reads the original serial logs. It reproduced 228 expected
contract values over 16 observed guests. These were known logs. The
original diagnostic remains a failed measurement check. This is a
symbolic learning result with access to a finite equivalence teacher.
An unchanged copy later recovered all 4,920 expected check values
from [192 additional Linux 6.12.100 logs](streams/results/transport.json).

## Which costs have actually disappeared?

The direct paths remove a **per-request conventional source build**.
The work moves into specifying the desired behavior, designing machine
layouts, training weights, choosing among proposals, checking outputs
and maintaining the shared runtime. In a broad sense the writers still
perform compilation because they map a specification to machine code.
An engineering comparison has to charge for the work that remains.

In [four timed experiments](lab/SPEED.md) we created and checked 6,880
programs for 288 distinct target functions. The direct prompt writer
took a median 4.70 ms through validation against 6.50 ms for TinyCC
given prepared C. The neural curve writer with an exact fallback took
6.63 ms on a separate set where exact search alone took 5.07 ms.
On 127 of those 128 tasks the direct exact solution got to a checked
program faster. A count of candidates eliminated cannot replace elapsed
time.

The [fifth experiment](lanes/README.md#is-creating-the-second-executable-worth-it)
asked when the extra model in method 18 paid for itself. We checked
5,120 creations and 20,480 subsequent runs on 256 other functions.
At 3,465,600 bytes, the median paired speedup for creation, validation
and one use was 2.65× from a sentence and 2.84× from a curve. At 4 KiB
neither comparison showed a clear advantage. These are results for a
small grayscale language on one machine.

The [sixth experiment](batch/README.md#what-gets-faster) held the writer
fixed and changed how many requests shared a process. Across 8,192
functions, one call per 256 programs gave a 73.08× paired speedup
over launching the same executable once per request. This counts
creation in memory. Including individual file checks and execution
reduced it to 1.74×. A resident Python library using the same learned
rules had slightly lower median time through verification than the
native batch writer. Starting fewer processes explains much of the
opportunity.

The [seventh experiment](check/README.md#how-long-did-generation-and-checking-take)
asked whether checking could also be batched. A second program with
569 bytes of directly encoded instructions checks both arithmetic
paths and the entire archive against independent response curves.
Creating and checking 256 programs took a median 3.22 ms, a 3.42×
paired improvement over checking the same files in resident Python.
For single requests the Python reader won. Saving, reading back and
running all 256 files raised the median total to 157.38 ms. The
arithmetic check cannot test system calls or the loader.

The [Linux workload research](../hyperscale/README.md) is a different
experiment. Those kernels underwent conventional source builds. Their
instruction counts cannot be reported as gains from these writers.
Moving beyond bounded stream functions would require a model of memory
effects, error behavior, concurrency and a much richer independent
oracle. This lab covers two small domains where every local answer
can still be checked.
