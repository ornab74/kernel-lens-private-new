# Timing plan

Commit this design and the runner before collecting application timings.
The local model may still be generating answers. Wait for that work to
finish and for an idle model server before starting the timing run.

## Scope

Include all 16 assistant programs and every fully correct autonomous
program, keeping originals and paraphrases separate. Include applications
even if an implementation is slow. Wrong answers have model timings and
behavior records but are ineligible for execution speed comparisons.
Use the frozen `workload` case of each application from [cases.json](cases.json).
Validate the input and independent expected output hashes before
benchmarking. Compile the C reconstructed from each image. The compiled
implementations use the same algorithm, input format, service code,
system call restrictions, output buffering and limits. This isolates a
backend comparison. It does not measure performance against expert-written
C or an optimized production tool.

## Timing boundaries

* **Local model**. Use the original transcripts. Include prompt processing,
  generation and local transport from request to complete response.
  Separately report time in checking, overall time from starting the
  request to finishing the final visible check and batch wall time.
  The server is already loaded. Include failed attempts and retries.
  No new samples are drawn for the timing experiment.
* **Generation without the local model**. From saved answer text measure
  the parser, numerical text prediction, ELF creation from a parsed
  action plan, independent decoding and C reconstruction separately.
  These steps overlap. Do not add these numbers. Also time the complete
  path from saved answer text through a validated executable on disk,
  including writing and readback. Compare that path to the original
  instruction selector using the same saved model answer. Report an
  additional cold Python invocation through the replay CLI for local
  responses. The CLI includes producing C and diagnostic files.
* **C builds**. Start from the recovered source bytes, measure GCC at
  `-O2` and TinyCC separately, including process launch and linking.
  Both recompile the entire support library. The direct path reuses
  a prebuilt support library and does not include its development costs.
  A comparison of these costs does not establish faster creation of an
  application from a request.
* **Running the applications**. Each observation is a new child process
  with input and output pipes. Include launch, reading, computing,
  writing and process exit. Compare exact output and status on every
  observation, including warmups. Do the comparison outside the timer.
  Any disagreement stops the benchmark. There is no timeout censoring
  and no outlier trimming. A timed-out or incorrect run invalidates
  the result.

## Design

Use a single pinned CPU, an executable temporary filesystem and a
monotonic high resolution clock. Record environment characteristics and
versions. Warm filesystem caches and resident Python models are intended.
Allow other host variability. Run two unreported warmup rounds and 24
measured rounds per eligible program. In each round shuffle the order of
applications. Within a program, balance the order of the two writers,
the two C builds and all six permutations of the three execution paths
over the measured rounds. Rebuild both C files every round. Preload inputs
and independent answers outside the timers. Use deterministic shuffles
with seed 290181. Check every predicted image, translation and process
result. Preserve raw nanoseconds and hashes. No parallel runs.

Report the median for each task and method, plus the median of paired
elapsed-time ratios with direct native in the numerator for execution.
A ratio below one means lower elapsed time for the direct image.
Combine per-task ratios with an equally weighted geometric mean within
each track. Use a circular moving-block bootstrap of paired rounds with
block length four and 2,000 resamples. Use the same sampled round indices
across tasks to preserve shared round variability. Show the 2.5 and 97.5
percentiles. These intervals describe timing noise for this fixed suite
on this host. They cannot establish generalization to other programs,
hosts, compilers or user populations.
