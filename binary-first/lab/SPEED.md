# How long does it take to create a working program?

**The short text writer saved time on all 128 four-step prompts.** The
median time through validation was 4.70 ms from a prompt and 6.50 ms
for TinyCC given equivalent C. The paired time ratio was 1.36, with a
95% interval from 1.33 to 1.41. The neural writer for a different
task, inferring a filter from its outputs, took longer than the exact
search on 127 of 128 tasks. Both results matter when choosing a method.

[Try the text writer](../words/README.md) ·
[Run the neural and exact writers](README.md) ·
[Inspect all measured records](https://github.com/ornab74/kernel-lens-private-new/commit/fc3617e)

## What the clock includes

The experiment starts with an available description of a grayscale
filter. This can be a short sentence, four known arithmetic operations
or a complete 256-byte table of outputs. The compiler receives equivalent
prepared C and a reusable object implementing the stream loop. Each
generated program reads and writes one unsigned byte per pixel.

- **Create** ends when the executable has been written and closed.
  It includes process launch for the standalone methods.
- **Through validation** adds file readback and a fresh execution
  checking 437,552 output bytes. This input contains 17 complete
  gray ramps and a channel from the real GUI screenshot. The direct
  paths also check that the bytes describe the expected program.
- **Run** is measured separately for 3,465,600 bytes, including
  process launch and file I/O. Every output is checked after timing.

We timed **6,880 individual creations with validation** and 3,072
separate stream executions across four protocols. The first two use
the same 32 functions. The two 128-task samples are disjoint from
those and from each other. In total there are 288 distinct timed
target functions. Each creation experiment used five rounds, one
warm-up per method, randomized order within rounds and a new path per
file. The stream measurements used three rounds. No timing sample was
dropped or selected from repeat sessions.

For paired results, divide the comparator time by the writer time
for the same task and round. Take the median within task, then the
median across tasks. Values above 1 favor the writer. The resulting
ratio can differ from a ratio of the two unpaired median times.
Intervals are percentile estimates from 10,000 bootstrap resamples
of whole tasks, conditional on this particular machine and session.
They do not capture machine-to-machine variation.

## 1. A sentence versus prepared C

The 128 prompts are the first four-clause cases in the
[new composition cohort](../words/evidence.json). Each requires a
function absent from the original 85,258-function catalogue. The model
reads English words from its small vocabulary, predicts individual
arithmetic bits, and writes the program. The compiler receives the
matching C string with no charge for translating from English.

| New process | Create, median | Through validation, median | Through validation, p95 | Run, median |
|---|---:|---:|---:|---:|
| Word Writer | 1.502 ms | 4.703 ms | 6.401 ms | 11.533 ms |
| TinyCC | 2.502 ms | 6.497 ms | 8.259 ms | 13.398 ms |

The creation-only paired ratio was **1.696** [1.634, 1.917].
Through validation it was **1.362** [1.334, 1.408], equivalent to
about 26.6% less elapsed time at that ratio. All 128 task medians
favored the direct writer on both measures. Its vocabulary, file
layout and bit model were available in advance. A person who knows
the instruction layout can also write a fast parameterized emitter.
These timings cannot attribute the difference to learning alone.

[Plan](../words/TIMING.md) · [Code](../words/timing.py) ·
[Every observation](../words/observations.json) · [Results](../words/speed.json)

## 2. A function specified by its outputs

Here the native processes receive all 256 requested pixel values.
The neural path calls `proof-brain`. A refusal starts a second,
exact process, `proof-join`. The alternative goes straight to that
exact search. A third writer puts the entire response on a read-only
page. TinyCC receives equivalent arithmetic or table-based C.

| New process | Create | Through validation | p95 through validation | Run | Median file |
|---|---:|---:|---:|---:|---:|
| Neural, then exact on refusal | 3.489 ms | 6.626 ms | 8.312 ms | 12.874 ms | 535 B |
| Exact join | 1.587 ms | 5.067 ms | 6.426 ms | 12.825 ms | 535 B |
| Native table | 1.522 ms | 4.255 ms | 5.008 ms | 6.749 ms | 4,352 B |
| TinyCC arithmetic | 3.203 ms | 7.017 ms | 8.871 ms | 14.445 ms | 1,012 B |
| TinyCC table | 3.182 ms | 5.844 ms | 7.419 ms | 9.362 ms | 1,156 B |

The main comparison was the neural path against arithmetic TinyCC.
The creation-only interval includes a tie. After validation the
advantage was small and positive. The exact writer was both more
reliable and faster in this domain.

| Writer / comparator | Creation ratio [95% interval] | Through validation [95% interval] | Tasks faster through validation |
|---|---:|---:|---:|
| Neural / TinyCC arithmetic | 0.933 [0.904, 1.097] | 1.064 [1.038, 1.106] | 84 / 128 |
| Exact / TinyCC arithmetic | 1.992 [1.929, 2.032] | 1.401 [1.340, 1.429] | 128 / 128 |
| Native table / TinyCC table | 2.048 [1.954, 2.086] | 1.513 [1.462, 1.542] | 128 / 128 |
| Neural / exact | 0.453 [0.440, 0.674] | 0.760 [0.730, 0.786] | 1 / 128 |

The network accepted 56 tasks and refused 72. As a descriptive check,
the 280 successful first attempts took a median 2.190 ms to create
a file. The 360 attempts requiring an exact fallback took 3.678 ms.
They were different tasks, so the difference does not isolate the
cost of a second process.

[Plan and compiler pin](TINY.md) · [Code](tiny.py) ·
[Every observation](results/tiny-times.json) · [Results](results/tiny.json)

## 3. What changes against GCC?

Using the earlier 32 functions, each process received the same type
of specification as in section 2. The neural writer accepted 11
functions and the exact fallback handled the other 21.

| New process | Create | Through validation | Through validation p95 | Paired ratio against GCC -O2 through validation |
|---|---:|---:|---:|---:|
| Neural, then exact | 3.657 ms | 7.048 ms | 8.695 ms | 4.250 [3.949, 4.470] |
| Exact join | 1.612 ms | 5.223 ms | 6.567 ms | 5.516 [5.182, 6.015] |
| Native table | 1.533 ms | 4.209 ms | 4.935 ms | 7.084 [6.919, 7.593] |
| GCC -O0 | 24.300 ms | 27.627 ms | 37.664 ms | — |
| GCC -O2 | 26.708 ms | 29.372 ms | 35.249 ms | 1.000 |

The paired neural creation-only ratio against GCC -O2 was 7.395
[7.027, 9.500]. The larger difference against GCC depends on process
and toolchain costs. The two compiler experiments have different samples
and ran at different times. Compare within each matched protocol.

[Plan](WRITERS.md) · [Code](writers.py) ·
[Every observation](results/writer-times.json) · [Results](results/writers.json)

## 4. When the operations are already known

The first design also measured direct emission from a four-operation
recipe in a resident Python process. It is an example of amortizing
initialization. Times below use the same 32 functions as section 3,
but independent runs with their own GCC observations.

| Method | Create | Through validation | Run |
|---|---:|---:|---:|
| Resident scalar | 0.100 ms | 3.909 ms | 14.220 ms |
| Resident sixteen-lane SSE2 | 0.133 ms | 1.559 ms | 3.041 ms |
| Launch Python CLI | 67.901 ms | 71.860 ms | — |
| GCC -O0 | 32.160 ms | 35.798 ms | — |
| GCC -O2 | 32.193 ms | 35.354 ms | 7.304 ms |
| Resident table from response | 0.084 ms | 2.929 ms | 6.801 ms |
| New native table writer | 1.506 ms | 4.204 ms | — |
| Resident complete catalogue | 0.126 ms | 1.590 ms | — |
| Resident exact search | 0.783 ms | 2.265 ms | — |
| Resident neural ordering plus exact search | 0.857 ms | 2.339 ms | — |

The resident vector path had a paired ratio of **23.05** [21.91, 23.41]
through validation against launching GCC -O2. It had a known recipe,
a warm process and an explicit 16-pixel loop. The compiler received
a scalar function called by an existing loop, which limits vectorization.
The direct scalar program took nearly twice as long to process the
large input as GCC -O2. Launching the Python CLI each time also lost
to GCC on creation and total time. A user choosing a technique needs
to decide whether the generator can stay loaded and how often each
generated program will run.

Earlier, learned ordering reduced the number of proposals checked by
[42.9 times](BACKWARD.md). The elapsed-time ratio through validation
against plain exact search was only 0.959 [0.898, 1.066]. The work
to predict a good search order can consume the savings.

The complete catalogue contains every timed response. Its expansion
took 424 ms during setup. Indexing the shorter fragments took 38.6 ms
and loading the first neural model took 3.7 ms. Assembling the reusable
entry object took 32.0 ms. Sending 32 response tables in a single batch
to the native factory took 0.641 ms at the median to receive all 32
images in memory. This batch measurement excludes individual files
and process validation, so it cannot be compared with the total column.

[Plan](TIMING.md) · [Code](bench.py) ·
[Every observation](results/timings.json) · [Results](results/speed.json)

## Follow-up with the same 16-pixel interface on both sides

In [a subsequent timing study](../lanes/README.md#is-creating-the-second-executable-worth-it)
we gave GCC explicit vector C and a 16-pixel loop. A second native
writer learned to produce the vector body from a scalar program.
Execution times for the two vector implementations were close. Against
the original scalar writer, the native pair used about 62% less time
from a prompt and 65% less time from a curve on the largest
input, counting creation, a 271-byte check and one subsequent run.
At 4,096 bytes neither comparison was decisive. The follow-up uses
256 other functions and a new validation protocol. Its 5,120 builds
are counted separately from the four experiments above.

## What if many programs are needed at once?

The [batch experiment](../batch/README.md#what-gets-faster) kept the
native writer fixed and changed its launch count. It created 256 files
in memory in a median 2.10 ms with one call. Individually writing and
running the files brought the median to 183.90 ms. The paired speedups
over one launch per prompt were 73.08× and 1.74× respectively. The
experiment includes the earlier two-process pipeline and a resident
Python implementation. It used 8,192 additional prompt tasks.

The [seventh study](../check/README.md#how-long-did-generation-and-checking-take)
timed the same writer with two checkers on another 8,192 distinct
functions. Creation plus checking took 3.22 ms per 256 programs with
the native checker and 11.01 ms with the resident Python reader.
The paired gain was 3.42×. The Python reader won for single requests.
Checking the arithmetic in memory leaves actual loading and execution
as separate tests.

## Recheck the calculations

```sh
cd binary-first
python3 -B replay.py --history
```

Use a full Git checkout for `--history`. Omit that flag for a ZIP.
This verifies the stored measurements and recalculates the statistics.
It does not run another timing trial. The records identify compiler
versions, code hashes and observations. All four sessions used one
pinned logical CPU on a cloud Intel Xeon Platinum 8573C host, Linux
x86-64, Python 3.12.14, NumPy 2.3.5 and memory-backed files. No kernel
guest ran during measurement. GCC was Debian 14.2.0-19 and TinyCC
was 0.9.27.

Prior training, producing the input specification, installing tools,
writing the shared runtime, durable storage and distribution are
outside these measurements. None of these programs builds Linux or
Chromium. The separate kernel experiment used conventional builds.
