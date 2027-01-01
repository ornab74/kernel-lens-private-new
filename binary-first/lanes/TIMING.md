# How much input pays for the extra writer?

The scalar latency results in [the first four studies](../lab/SPEED.md)
motivated this comparison. We have seen the paired examples and
[correctness results](evidence.json). A functional smoke check with two
inputs per interface verified the mechanics without retaining or
displaying timings. This plan and [the analysis](measure.py) precede
the full timed experiment.

## Start at two different interfaces

- **Text.** Take the next 128 four-clause requests in the published
  [composition order](../words/validate_words.py), skipping the first
  128 used by [the initial text timing](../words/TIMING.md).
- **Curve.** Remove the 160 previously timed grayscale functions from
  the 15,210 original held-out responses. Sort the remaining responses
  by SHA-256 of `proof-lanes-timing-v1/` and their exact 256 bytes.
  Take the first 128. Use the exact writer on this panel because it won
  the earlier matched comparison with the neural writer.

Each task has four paths. They are the original scalar writer, the
same writer piped into `proof-lanes`, the vector writer starting with
an already available scalar file in memory, and GCC -O2 given the
recovered vector C in memory. Only the first two have the same starting
conditions. The last two measure the cost of consuming an existing
representation. GCC uses a reusable [stream object](entry.S) with
the same 16-pixel call boundary and scalar tail as the direct writer.
The GNU C source includes explicit vector operations. The compiler
gets that source and the stream object for free.

## One creation and one subsequent use

Use a resident Python harness, memory-backed files, no QEMU system
guests, one pinned logical CPU and new processes for all paths. Do a
warm-up per interface and method. Use five rounds in a fixed hash
shuffle of requests and paths within request. Time creation including
setting file permissions. The piped method includes both processes.
Check every new file by reading it and running a fresh process on a
complete 256-byte gray ramp and 15 tail values. Direct programs also
have to pass full readback and match the expected behavior.

Measure a further four separate invocations of each file in shuffled
order. Start with an open input and an empty output on memory-backed
storage. Include process launch, stream I/O and exit. Verify the complete
output outside the execution timer. Sizes are 4,096 bytes, 65,536
bytes, 437,552 bytes and 3,465,600 bytes. The first two use repetitions
of a complete ramp. The last two use the GUI channel and earlier fixtures.

For each size, sum creation, the initial validation and **one**
subsequent execution. This models a separate one-use workload at each
size. All four use measurements of the same creation. A previous run
may have warmed the file cache. The clock excludes deployment, durable
storage, source preparation and model fitting.

## Criteria

The eight primary estimates compare the piped vector path with its
scalar origin for the two interfaces at four sizes. Divide the scalar
sum by the vector sum in each task and round. Take the median within
task, then the median across tasks. Resample whole tasks 40,000 times
within an interface. Use the same resamples for all its estimates.
Report two-sided percentile intervals with tail probability
0.05 / (2 × 8) per tail to allow for the eight comparisons.

Require the lower limit above one to favor the vector writer. Report
the smallest **tested** size where this holds and continues to hold up
to the largest size. Do not interpolate between observations. State
when no such size exists. Also report times, the number of tasks won
and descriptive results against the two other paths. The observations
share one host, vocabulary and setup. The intervals reflect variation
among tasks in this sample. A new host could give different thresholds.

Run `TMPDIR=/dev/shm python3 -B measure.py record` on Linux x86-64
with Python, NumPy, GCC and executable tmpfs. Use a clean copy without
existing timing outputs. Use `python3 -B measure.py verify` on the
published copy to reproduce the analysis without launching the programs.
The Python subprocess coordinator is part of these timings. Its pipe
handling, scheduling and wait overhead can be important at these sizes.
