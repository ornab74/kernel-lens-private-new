# From desired behavior to a Linux program

## What we will test

The [first binary](hello-proof.hex) was written byte by byte by an LLM.
It prints a fixed line and exits. The [desktop application](../README.md)
uses a shared Python and Tk runtime. The next question is whether an
actual learned decoder can produce useful, previously unseen native
programs whose whole input domain can be checked.

Use grayscale tone curves. Each image consists of one unsigned byte
per pixel. Its transform applies the same function independently to
each pixel. There are exactly 256 input values per pixel. Every emitter
must reproduce all of them, preserve order and handle short final
buffers. Hardware is Linux x86-64. A regular executable receives raw
pixels on standard input and writes raw pixels on standard output.
The stream code, stack discipline and operating-system interface are
fixed. Model outputs are confined to a finite catalogue of arithmetic
instructions. Pixel values supplied by users are data throughout.
No generated program needs an interpreter, compiler or dynamic library
at run time.

## Learned experiment

1. Combine inversion, doubling, halving, quantization, filling low
   bits and saturating brightness adjustments. Enumerate compositions
   through four operations. Collapse identical 256-output response
   tables. Prefer fewer operations, then fewer machine bytes, then
   byte order. Record collisions and all vocabulary bytes.
2. Hold out one fifth of the functions first reachable at four
   operations by hashing the entire output table with a fixed prefix.
   All equivalent programs belong to the same partition. Train on the
   remaining functions. The shared instruction vocabulary is deliberate.
   No stored catalogue of held-out answers may be used to generate a
   neural prediction.
3. Train a small network to predict the native instruction fragment at
   each of four positions from the requested response. Freeze its
   weights and a position-frequency comparison model before scoring.
   Evaluate exact behavior of the first proposal, first 16 and first
   64 candidates ordered by joint log score. Use every held-out
   function. Verify each submission on all 256 inputs. A miss counts
   as a miss even when an exact fallback succeeds.
4. Compare exhaustive short-program synthesis, a backward search over
   possible intermediate values, and a data-table implementation.
   Report these separately from neural accuracy. Run emitted programs
   as native processes, including an independent ordinary C build of
   the recovered expression. Check the input grid and lengths around
   vector and buffer boundaries. Also test a real raster input. Count
   native executions separately from in-memory comparisons.

## Time and scope

Use a common 32-task subset selected by output hash from the holdout.
Benchmark on one host, preferably with the kernel guests idle. Use
an existing toolchain for the conventional baseline. Record compiler
and flags. Compare generating a new executable from an available
four-operation specification with an incremental build using a reusable
entry object. Include a separately timed native generator that takes
raw table data. Count materialization in each path. Read back and
execute every output. Report generation, process validation and
end-to-end times, including any misses or fallbacks.

Measure the cost of inference from a full behavior table separately.
Do not attribute the time to train a model, obtain that table, generate
the shared application runtime or create the tools to one ordinary
build. Report those costs or their absence explicitly. Use paired
timings in a fixed randomized order and report medians, upper
percentiles and paired ratios on the tested tasks. Do not assume a
low generation time leads to a faster application. Compare actual
throughput of scalar, vector, table and conventional builds.

The work is an engineering demonstration on a finite family. It
cannot determine creation times for operating systems or browsers,
establish general program correctness, or certify novelty in the
research literature. The [kernel studies](../../hyperscale/unseen/PLAN.md)
have independent builds, claims and evidence.
