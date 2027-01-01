# Host creation, first result and execution

The six-series VM experiment has a separate [plan](../kernel/PLAN.md).
This schedule applies to one pinned Linux host CPU with executable
tmpfs. No other lab CPU-intensive job will run during collection. Other
workload on the shared host may affect the numbers. Use exactly one
warm-up and nine measured rounds. Shuffle the order of prompts and
the order of implementations within each prompt with the published
seed. Keep warm-ups in the raw record. Use fresh output names in the
sense that no destination exists before any trial. Let file and page
caches warm normally. There is no cold-cache claim.

## Applications and controls

* The primary application panel has 80 prompts. Include all 16 held-out
  configurations per original tool and 16 numeric queries on the symbol
  table, two at each length from 2 through 128. Use the first arithmetic
  and first threshold query for column 2 at each length. These choices
  are fixed before timing.
* Keep separate results for the two TSV reports with awk equivalents,
  the 16 held-out telemetry policies (creation only), and five larger
  replays. Repeat the KUnit and HTTP logs eight times, the symbol sizes
  16 times and the TSV symbol table three times. Tile the P6 screenshot
  three times in each dimension. These increase byte volume without
  adding independent observations.
* Input and expected answer bytes, prompts, source files, target images,
  writer hashes, and utility flags are fixed by the schedule. Use LC_ALL=C
  for execution. Pass the same input to all implementations of a query.
  Compare every output file and require successful process exit. The
  policy has a different execution interface from its verification
  program, so report kernel performance separately.
* Time invoking the shipped native writer with a prompt. Also measure
  optimized GCC and TinyCC starting with recovered C already available.
  Give the compilers free source preparation, include launching them
  and any subprocesses they use, and require an executable on disk.
  The generated worker has a static runtime and the C versions use
  libc. All install the same worker policy before processing input.
  Compare with GNU grep, GNU sort and awk where their flags reproduce
  the selected input and output contract. These pre-installed utilities
  have no build cost and need not install our policy.
* Time two lower-cost controls separately. An in-memory cache already
  has the exact requested file. A hand-written Python encoder starts
  with parsed fields, a loaded runtime and no process startup. Neither
  needs to recognize a prompt. Both must materialize a byte-identical
  file with the same mode. Their timing ends before verification.
  They bound the claims one can make about a learned approach.

## Accounting

Measure elapsed nanoseconds with the monotonic Python performance clock.
The process-level measurements include the caller's process-management
costs. Exclude fitting, source recovery, fixture creation, preparing the
command arrays, and cleanup. Measure creation through closing the new
file, including making a generated application executable. Measure
execution of the newly created program on the input, including opening
and closing its stream files. Measure the first checked result from the
start of creation through byte comparison with the prepared answer. This
last clock includes a full readback check against the known identity and
the independent native decoder before running model output. No model
output with an unknown encoding will be executed. A first checked result
uses an existing expected answer, which would not be available on a truly
new task.

Store every observation, size and order. Report medians of per-prompt
trial medians. For speed ratios first divide the two times within a
paired trial, take the median over rounds, then summarize across prompts.
Use a fixed-seed nonparametric bootstrap of prompt medians within each
application and a stratified bootstrap balancing the five primary
applications. Use 20,000 draws and 2.5 and 97.5 percentiles. These are
descriptive sensitivity intervals over this prompt set. Prompts share
code and inputs and are not independent samples of all applications.

Report the slower results, including repeated-use costs. For each prompt
estimate cost at 100 executions by adding 99 times the median standalone
execution time to the first checked result. This accounting scenario
assumes a new process on each invocation and no further checks. It is
not an additional timing trial. Do not convert any generation ratio to
an application, compiler, kernel or engineering productivity claim.
