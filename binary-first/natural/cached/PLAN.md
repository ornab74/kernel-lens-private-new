# A comparison that lets C cache the support code

The [primary benchmarks](../study/TIMING.md) time rebuilding an entire
recovered C file including the support code. The direct writer already
contains its copy of that code. This additional experiment gives GCC
and TinyCC the opportunity to compile the service layer once per ABI,
outside the timed application builds.

## Design fixed before measuring

Use every successful program in the batch, interactive and automatic
repair catalogs. Keep the six catalogs separate. For each application
prepare five independent creation paths.

1. Run the portable byte predictor on the compact typed application plan.
2. Compile and link the labelled application C with GCC at `-O2`.
3. Compile and link the labelled application C with TinyCC.
4. Compile and link the structured application C with GCC at `-O2`.
5. Compile and link the structured application C with TinyCC.

For each compiler, compile its own support object in advance and record
the cost once. The labelled and structured application bodies remain
exactly as lifted. Replace the common C support definitions with their
declarations. Precompute these declarations and the compact plan before
timing. Rebuild the writer only in a separate reproducibility check.
The workloads and expected outputs are the same ones as the primary
study, including whole input streams for interactive programs.

For each method start with the request-specific data already in memory,
no output file and warm filesystem caches. Time a new external process,
providing the corresponding data on stdin, creating a real executable
on tmpfs and reading the entire result back. Include creating and setting
permissions on the writer's output. Compiler timings include linking.
No LLM, parsing of the natural-language intent, source recovery, private
directory creation, ABI preparation, subsequent hashing or workload
execution is in this interval. This measures two different *ready-to-build*
representations. A C parser still has work to do. Writing the packed plan
also takes work and is outside the interval.

Run the five files on the same input, measuring each entire child process
from launch through captured output and exit. Require exact bytes,
status zero and clean standard error. Require predictor identity with
the archived executable. Stop on a failure. Perform two discarded warmup
rounds and 20 measured rounds on one pinned CPU. Shuffle application
order each round. Independently balance creation and execution order
for each application using a five-treatment Williams design and its
reverse. Each method appears four times in each position. Each ordered
pair of different methods occurs four times in adjacent positions.

Store nanoseconds, execution order, build sizes, file hashes, workload
digests and the host description. For the per-application estimand take
the median of 20 paired ratios of direct time to alternative time.
Aggregate by the geometric mean within each catalog, giving each
application equal weight. For descriptive 95% intervals use 2,000
matched resamples of circular blocks of four rounds. Do not pool the
overlapping catalogs. Report absolute times for both creation and
execution. A value below one favors direct emission for that particular
cost. It makes no prediction about prompt-to-program time, kernel
performance, other machines or workloads.
