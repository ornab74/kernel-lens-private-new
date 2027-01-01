# Time from a short prompt to a checked Linux executable

The [correctness experiment](evidence.json) has finished. No timing
observations have been collected. This comparison covers only the
[controlled language](PLAN.md). It cannot predict how long a person
or a large model would spend writing a correct prompt or C program.

Use the first 128 four-clause cases in the published composition order.
Give the native writer only the English prompt on standard input. Give
the pinned [TinyCC](../lab/TINY.md) process the equivalent preconstructed
C on standard input with the reusable stream object. Charge neither
method for acquiring its specification. The writer's time includes text
processing, bit prediction, output and setting executable permissions.
The compiler's time includes reading its C and creating the linked file.

Use one CPU, no active QEMU system guests, memory-backed storage and
a new process and file for every request. Warm up each method once.
Run five rounds with a reproducible shuffle of the tasks and of the two
methods within each task. Keep every observation. Check the resulting
programs with the same 437,552-byte input as the earlier trial. The
writer also has to pass byte recognition and instruction readback.

The primary statistic is elapsed time through validation, expressed as
TinyCC time divided by writer time. Require the entire paired two-sided
95% interval above one for a positive result. Take the median ratio
of the five paired rounds within each task, then the median across
tasks. Use 10,000 percentile bootstrap draws of whole tasks. Show
creation-only performance separately. Measure full-stream throughput
on 3,465,600 bytes with three rounds over the last generation for each
task. Count process launch, file I/O and exit. Check the output after
stopping the execution timer.

Both methods emit a scalar stream program. A different compiler,
optimization level, batch mode, hand-built emitter or SIMD implementation
can change the answer. This test compares complete working paths.
It cannot isolate the effect of learning.
