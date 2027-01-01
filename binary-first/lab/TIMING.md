# Measuring time to a usable program

The first [plan](PLAN.md) specifies 32 tasks chosen by SHA-256 from
the held-out population. This document fixes the implementation details
after the correctness experiment and before collecting timing data.

The task is a scalar grayscale filter reading and writing files through
standard input and output. Compare generation from **available recipes**
and generation from **available behavior tables** separately. It can
take real work to get either specification. The clock starts after it
is available. All measurements use local storage in memory. Time from
request through validation includes one independent process, the same
raw test input, and output comparison. It excludes fsync, packaging,
uploading and deployment.

## Available four-operation recipe

- The resident emitter writes a scalar or SSE2 ELF. The new-process
  case launches the normal Python command with the four operation names.
- GCC receives an equivalent recovered C function from memory, at `-O0`
  and `-O2`. Compile and link the function against the already assembled
  input and output loop. The compiler receives a free prepared source
  string. Its reusable object has the same call-per-pixel contract as
  the scalar emitter. Do not charge it for compiling unchanged I/O.
  Use a static binary without libc or start files in every case.

## Available 256-byte response

- A trained model with an exact search, the same search in short-code
  order, and a complete precomputed library each emit a vector program.
  The library explicitly contains the test responses. It measures the
  utility of caching this whole finite domain. It has no predictive claim.
- A second pair simply stores the response on a read-only page,
  through the resident Python emitter or a new native writer process.
  Both approaches can represent mappings outside the synthesis alphabet.

## Sampling and controls

First run each path once to warm up code and caches. Do five rounds over
all 32 tasks. Permute tasks and methods within each task by fixed hashes.
Each output gets a fresh file. Report generation, verification and total
time in milliseconds. Pair scalar, vector and fresh CLI totals with the
same task and round at both compiler levels. Also pair neural with exact
search. Values greater than one favor the method named first. Compute
the median paired ratio for each task. Report the median of these 32
task medians and a percentile interval over 10,000 resamples of whole
tasks, conditional on the machine and this session.

Separately time each scalar, vector, lookup and `-O2` program over eight
copies of the same 760 by 570 raster channel in a tmpfs file. Use three
rounds per task in hash order. Include process launch, reads and writes.
Verify all output bytes outside this throughput timer. Also time one
batch of the native writer producing all 32 tables per generation round
and verify each byte of its output. Retain every timing, including stalls.
Keep the kernel guests idle during collection and pin the benchmark to
one available logical CPU. No claims about dedicated hardware or large
project builds follow from this benchmark.
