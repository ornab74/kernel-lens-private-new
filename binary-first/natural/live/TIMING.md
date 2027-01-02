# Interactive timing protocol

Compare every fully correct assistant or local selection on its own
fixed long transcript. The two groups stay separate. Inherit the
[batch design](../study/TIMING.md) for balancing, warmups, repetitions,
single-CPU affinity, tmpfs, GCC, TinyCC and moving block resampling.
Measure after language inference and other guest jobs finish.
The measurements below are inclusive and overlap.

* Time parsing, predicted code bytes, complete ELF creation, independent
  decoding, recovery of labelled C and recovery of structured C. Compare
  the action model and the earlier instruction model in balanced order.
  Both write a new file and verify it on disk. Re-run the command-line
  replay separately. Check the application and both C hashes.
* Record the one-shot execution of the standalone interactive writer
  from a compact typed packet already in memory, including process launch
  and the byte transfer. It must exactly match the archived ELF.
* Compile labelled C with each compiler, including all support code.
  Check direct, GCC and TinyCC variants first with all commands available
  together, then with a single process per variant over open pipes. In
  both modes, use the same balanced permutation, the exact same commands
  and the same reference bytes. Validate every result. Never rerun to
  improve a timing.
* For online operation record the elapsed nanoseconds from starting
  the process to final successful exit, the first exchange inside the
  pipe loop, and the median and nearest-rank 95th and 99th percentiles
  of the remaining individual exchanges. A single exchange begins just
  before writing a command and ends when its complete response has been
  read and compared. First exchange time excludes the parent's initial
  process creation. Wall time includes it. Timing includes the Python
  parent, validation, OS scheduling and pipe overhead. These measurements
  cannot isolate the CPU cost of the application alone.
* Archive per-round data and response summaries. Collapse repetitions by
  median. Report the geometric mean of within-program median paired ratios
  and 95% moving-block intervals with 2,000 draws and block length four.
  The number of applications counts successful requests within a track,
  with no failed application represented by a zero runtime.
* Keep model request time, feedback, exact token counts and retries
  separate. There is no model at execution time. The batch and online
  workload observations do not estimate the latency of unconstrained
  natural-language development.
