# Which native writer gets to a checked program fastest?

The [first timing design](TIMING.md) predates both native synthesizers.
Keep that comparison intact. Use the same 32 held-out behaviors, one
resident harness, a single pinned logical CPU, a fresh output path on
memory-backed storage, one warm-up per method and five rounds. No
QEMU system guests may run during collection. Randomize the order of
the tasks and the order of methods within each task using fixed hashes.

Compare five **new-process** paths. Each has an available specification.
Give GCC a prepared C implementation and the original reusable input and
output object. Give each other process the entire 256-byte behavior.
All timing starts after specification preparation. A request starting
from prose or a partial set of examples would have additional costs.

- `gcc0` and `gcc2` use GCC and its normal link step at `-O0` or `-O2`.
- `factory` always emits the native read-only table program.
- `join` always starts the exact five-probe writer.
- `learned` starts the native causal model. If it declines with no
  output, start the exact writer. Include both process costs. Report
  acceptance separately. The benchmark tasks all have an arithmetic
  solution. The arithmetic writers must never fall back to data tables
  for them.

Time creation through a closed executable file and verification through
completion of an independent filter process. Verification includes
reading the ELF, checking the recognized layout for the three direct
writers and comparing every response on the same 437,552 input bytes.
The times include process launch. Exclude setup, training, durable
storage, download and distribution. Retain all measured times.

Report generation and total times, medians and upper percentiles.
The primary pair is `learned` against `gcc2` including verification.
Show the ratios against `gcc0` and both non-neural writers as well.
Divide the comparator time by the named path's time, take the median
within task, then the median over 32 tasks. Use 10,000 resamples of
the task medians for percentile intervals. Timing claims are restricted
to this one machine, these implementations and this workload. The exact
join and table methods might be preferable to the neural method even
if all three beat GCC.
