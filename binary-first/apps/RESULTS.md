# Can a learned writer produce useful Linux programs before C exists?

[Try the writer](Studio.html) · [Run the examples](README.md) · [Reproduce the measurements](REPRODUCE.md)

## Main results

1. **Creation is fast for a narrow family.** On 80 held-out prompts,
   the original predictor materialized a file in a median 0.432 ms.
   The median paired speed ratio through a first checked result was
   22.92× relative to GCC and 2.87× relative to TinyCC. Both compilers
   started with prepared C. A resident hand-written encoder took only
   0.266 ms to create a file from already parsed inputs.
2. **The first sequence test composes known operations.** From
   256 one-operation training files, the TSV model wrote 4,096 distinct
   programs containing two through 128 steps. All files and results
   matched their registered references. A single successful output can
   hide unvisited code, so we also report reachability.
3. **Optimizing the runtime mattered.** On six additional workloads
   selected after the revision was frozen, the ratio of original to
   revised host execution time was 1.55×. Combined guest instructions
   fell 20.84%. Kernel instructions alone fell 1.22%. The largest gains
   came from sorting and image conversion. One TSV report slowed down.
4. **The kernel result is workload-dependent.** In a replay of 16,384
   local server responses, an 80-byte kernel filter delivered exactly
   the 5,734 error records. Versus userspace-only validation, median
   host time fell 16.15%. With all records valid the filter increased
   time by 15.21%. The protection is local to the receiver. A sender
   can still consume resources and a valid record can be unauthenticated.
5. **A second pass on table performance paid off.** The [third
   version](table/README.md) matched 4,608 programs and the behavior of
   their C equivalents in 9,216 compiler checks. On the original 16
   prompts it improved on the previous worker in every case. It beat
   GCC at `-O2` on 21 of 31 jobs. The ratio of summed times across
   all 31 was 1.026×. GCC won seven of eight jobs on the largest table.
6. **Launching fewer writers saved the most kernel work.** Creating,
   checking and saving the same 256 table programs in one launch
   took a median 5.26 ms, down from 73.78 ms in one launch per
   program. Guest kernel instructions for this task fell 92.33%.
   The [paired test](bulk/README.md) used a known list of digests
   and included the per-file write. It excluded C recovery and
   execution of the new programs.

These are local research results. Across six stock Linux references,
the first three guest panels made 168 measured boots and recorded
7,488 intervals. A separate [in-guest generation check](boot/README.md)
added six functional boots and 114 intervals. The last batch comparison
added six measured boots and 228 intervals. The **180 boots** include
**7,830 intervals**, with 360 empty controls. They test Linux interfaces and
subject worker programs. They do not establish a change in the speed
of Linux in general, repair a CVE or qualify a production release.

## What learned and what was supplied

### Fixed applications

[The first design](PLAN.md) specifies five binary choices for each of
four Linux tools and a kernel policy. The runtime, native alignment,
interfaces and examples are engineered. The writer recognizes an
ordered set of phrases. It has no instruction to translate a source
language and no subprocess, remote model or dynamic linker on the
prediction path.

For each family, the 16 even-parity combinations of five binary choices
supply the rows of the response matrix $Y$. Each column is a **file
byte**, including header and padding. The design matrix $X$ has an
intercept and five signed choices. This half fraction has orthogonal
columns. The fitted coefficients can be represented exactly as integers
in units of half a byte.

```math
X^{T}X=16 I,\qquad W=2(X^{T}X)^{-1}X^{T}Y,\qquad
\widehat{y}(x)=\frac{xW}{2}.
```

[The fitting code](fit.py) checks integrality and exact reconstruction.
[The native writer](writer.py) adds and subtracts signed 16-bit
coefficient vectors, then divides by two. A search literal is supplied
as data in a fixed read-only slot. It never becomes an instruction.
The ELF has separate read/execute, read-only and zero-filled writable
regions and a non-executable stack.

All **80 training and 80 held-out configurations** matched their
intended files. No training-file copy reproduced a held-out file.
The nearest example differed by only one byte for search, HTTP and
telemetry, three bytes for PNG and four for sort. These small distances
are a strong reason to avoid general claims based only on exact file
accuracy. See the [prediction ledger](predictions.json) and
[training identities](training.json).

### Longer programs

The [sequence test](SEQUENCE.md) addressed that limitation. Each
operation maps an incoming unsigned 32-bit value to an outgoing value
or rejects a row. For a given phrase, the supervised example supplies
the aligned bytes of the native instruction sequence. If $b_j(n)$ is
the $j$th little-endian byte of the numeric argument, the response has
15 byte positions and a length coordinate.

```math
z(n)=[1,b_0(n),b_1(n),b_2(n),b_3(n)],\qquad
\widehat{y}_s(n)=z(n)W_s .
```

The [trainer](chain_fit.py) checks numerical rank and that rounding
every coefficient to an integer reproduces every training response.
An interval calculation bounds every predicted byte. For these trained
models each active argument byte has a single unit coefficient.
The [batch specialization](many_writer.py) checks this structure
explicitly. It can simplify the multiply-adds to placing bytes at
learned positions. The fitted transformation is therefore equivalent
to a small deterministic encoder for this representation. Evidence
for this particular encoding does not imply that all binary formats
are easy to learn.

The scalar instruction sequences have different lengths. A request can
move all later bytes. The writer uses the predicted length to concatenate
stages in order, with a common runtime for field selection, input, output
and confinement. The serialized prompt is absent. The [independent
reader](pipe_source.py) checks the complete image, recognizes each
operand, conditional return and terminator, then writes readable C.
It reconstructs an equivalent computation using known I/O templates.

| Held-out panel | Result |
|---|---:|
| Distinct files matched exactly | 4,096 / 4,096 |
| Rows per program | 64 |
| Generated operation positions | 131,584 |
| Positions reached by at least one reference row | 103,677 |
| Individual operation visits in the interpreter | 5,762,370 |
| Programs reaching their last operation | 3,444 |
| Programs with no surviving rows | 1,722 |
| Median byte distance to closest training file | 73.5 |
| Median for 128-step programs only | 847 |
| 128-step programs that reached the last step | 384 / 512 |
| Successful first-release C rebuilds and executions | 8,192 / 8,192 |

The Python interpreter supplies the visit counts. They are **logical
coverage**. We did not trace the native instruction path. The full chain,
its operands and all output bytes were verified separately. The fresh
runtime retained the same query semantics and passed another 8,192
rebuilds on this panel. Both versions used the same 4,096 queries.

[Original chain observations](chains.json) · [C identities](chain_recovery.json) · [Revised validation](wide/validation.json)

## Correctness and confinement

The fixed-application experiment compared 128 variants on 2,272
input contracts, including 912 expected errors, against a separate
[executable specification](oracles.py). The first and revised versions
each ran all these contracts across the predicted executable and the
two recovered C builds. Checks cover missing delimiters, short reads,
NUL records, signed limits, skipped or rejected malformed rows,
quoted request fields, PNG bytes and decoded pixels. GNU grep, GNU sort
and Pillow provided extra checks on matching subsets. Two prepared
queries also matched awk. The first pass observed all 384 original
worker processes after they added a seccomp filter and set no-new-privileges.

Every generated worker installs a fixed **15-instruction seccomp
policy** before reading input. The only admitted syscall numbers are
read on descriptor 0, write on descriptor 1, exit and exit_group on
the expected architecture. Guest tests confirmed two permitted transfers
and six expected denials in a dedicated process. The supervisor runs the
applications as uid and gid 65534. The kernel still sees process creation,
ELF loading and the confinement procedure.

[Resource checks](limits.json) exercised the exact 2,097,152-value sort
limit, an exact 64 MiB P6 input, 1 MiB record limits, failures immediately
past those limits and write errors using /dev/full. The revised pass
added 878 checks, including sort keys varying at just one byte position
and narrow image widths. No observed discrepancy establishes the absence
of all possible errors. The tests do not prove arbitrary safety of the
native runtime, caller, inherited descriptors or deployment environment.

## Creation, execution and reuse

The first [host schedule](timing/PLAN.md) covered 103 cases including
80 primary prompts, 16 filter-only creation cases, two extra query
reports and five bigger replays. There were 5,030 raw trials and
4,527 measured trials after warm-up. All data and program files were
on executable tmpfs. The host was Linux 6.18.64 on an Intel Xeon
Platinum 8573C with one CPU selected for each timing process. GCC
14.2.0 used `-O2` and TinyCC was version 0.9.27. Each worker ran in a
new process. The generated worker has no libc startup. Compiler outputs
use the C runtime. The system-level comparison includes that difference.

| Original tool, 16 prompts each | Writer creation ms | GCC creation ms | TinyCC creation ms | First result vs GCC | First result vs TinyCC |
|---|---:|---:|---:|---:|---:|
| Search | 0.426 | 87.844 | 6.554 | 40.14× | 4.63× |
| Sort | 0.431 | 111.069 | 6.545 | 20.47× | 2.39× |
| HTTP | 0.423 | 121.685 | 6.532 | 66.92× | 5.05× |
| PNG | 0.473 | 127.847 | 6.503 | 20.75× | 3.15× |
| Tables | 0.432 | 90.438 | 6.538 | 17.21× | 2.38× |
| All 80 | **0.432** | **111.069** | **6.532** | **22.92×** | **2.87×** |

First result includes creation, one process execution and comparing
with a prepared answer, including full generated-file recognition.
It excludes preparing C for the compilers, fitting the model, source
recovery and discovering the answer. These advantages are relative to
rebuilding from C each time. A cached artifact cost 0.048 ms to
materialize and a resident encoder starting with parsed fields cost
0.266 ms. Neither needed to start a new writer.

For positive cost $t$, each paired speed ratio is baseline divided
by subject. First compute the median within a prompt, then take the
median across prompts. Ratios need not equal the quotient of printed
medians. The 95% descriptive bootstrap intervals for the first result
were 20.31–26.32× against GCC and 2.79–3.31× against TinyCC.

For execution alone the original worker was faster than GCC on **68
of 80**, with a median speed ratio of 1.48×. It was slower in three
of the five larger replays. In an accounting scenario that charges
one checked result and 99 more executions, the median ratio against
GCC was 1.63×. The latter is an estimate from the measured components.
We did not time 100 invocations for each input. See [all primary ratios
and observations](timing/results.json) and [the raw timings](timing/host.json.gz).

## Batch experiment

The [paired batch study](many/TIMING.md) timed 720 trials including
warm-ups, checking 60,660 individual exports. The rate below divides
the batch size by median wall time. The ratios compare the same
number of individual writer processes with one specialized process.

| Queries in batch | Generated images/s | Checked files/s | In-memory speed ratio | Checked export speed ratio |
|---:|---:|---:|---:|---:|
| 1 | 722 | 630 | 0.95× | 0.95× |
| 16 | 10,452 | 5,796 | 9.42× | 5.43× |
| 64 | 34,629 | 9,834 | 29.36× | 8.63× |
| 256 | **79,350** | **11,881** | **67.26×** | **10.33×** |

These timings include the Python caller and pipe collection, with
a timeout on each launch. They are not directly interchangeable
with the file-writing timings in the first experiment. Checked export
includes static readback, prompt comparison, writing separate files
and a manifest. It excludes executing those programs and writing
recovered C. The 256-file checked speed ratio versus separate launches
had a 95% block bootstrap interval of 9.61–11.66×. The ratio comparing
full-matrix batch to specialized batch was 0.98× with interval 0.94–1.01×.
Sharing launch cost mattered. The smaller predictor's additional
speed benefit is inconclusive. [Batch data](many/results.json)

## Linux admission

How much work can Linux avoid if a receiver declares exactly which
messages it will consume? A generated **classic BPF** program makes
the first decision on a private Unix datagram socket. The kernel
checks the program when it is attached. The receiver then locks it
with `SO_LOCK_FILTER` and checks the contents of every delivered record
again. The baseline receives everything and applies the same userspace
check. Only the private receiver is affected. No extra privilege,
persistent service or change to a boot image is required.

### What the 80 bytes check

The writer takes five choices. A frame has exactly 32 or 256 bytes.
The first four network-order bytes are `TK`, a selected version of
1 or 2 and a level in either 2–7 or 5–7. One inclusive interval checks
that word. The next four bytes are a 16-bit device number, an 8-bit
event number and a required zero byte. Devices range from 1 to $D$
and events from 1 to $E$, where $D$ is 16 or 64 and $E$ is 8 or 32.

For the second word $w$, define

```math
u=(w-65792)\bmod 2^{32},\qquad
F=2^{16}(D-1)+2^8(E-1).
```

Subtracting 65,792 shifts both lower endpoints to zero. The test
requires all bits of $u$ outside $F$ to be zero. Why is this safe
when a subtraction can borrow across fields?

1. Every valid second word passes. Subtracting the two lower
   endpoints gives $2^{16}(d-1)+2^8(e-1)$ with the final byte zero.
2. There are exactly $DE$ distinct 32-bit values with bits restricted
   to $F$, because both ranges have power-of-two sizes.
3. Subtraction modulo $2^{32}$ is a bijection. Exactly $DE$ original
   words can pass. We have already accounted for $DE$ valid words,
   so no other word can enter by borrowing or wrapping.

The [decoder](packed_reader.py) reads the **predicted bytes**, checks
all jump targets and return values, reconstructs the first interval
and checks inclusion and cardinality for the second word. Across
32 policies the accepted header counts sum to 115,200, counting
overlapping configurations separately. The reasoning covers those
header predicates under classic BPF semantics. It says nothing about
payload integrity. Both the original and revised families also passed
58,432 Linux packet decisions each, with recovered C checked using
both compilers. [Validation record](compact/validation.json)

### What ran

All three panels used QEMU 10.0.13, one x86-64 vCPU with TCG, an
in-memory initial filesystem and no external network. Linux versions
were 6.12.100, 6.12.122, 6.12.123, 6.12.124, 6.13.12 and 6.14.11.
The [counter](../../kernel-system/tools/counter.c) separates high and low
guest instruction addresses between supervisor markers. The paired
change in instructions for baseline $a$ and candidate $b$ is

```math
\Delta(a,b)=100\left(\frac{b}{a}-1\right).
```

For each workload take the median paired change within each release,
then the median of six release medians. Negative values mean less work.
An instruction count is sensitive to the path taken, whereas native
elapsed time also reflects hardware, scheduling and I/O. Host times
below come from a separate, pinned Linux process. They exclude QEMU.

| Guest experiment | Measured boots | Intervals | Empty controls included |
|---|---:|---:|---:|
| [Buffers and first policy](kernel/PLAN.md) | 48 | 1,920 | 96 |
| [Revised policy](compact/METHODS.md) | 72 | 4,896 | 144 |
| [Revised applications](wide/TIMING.md) | 48 | 672 | 96 |
| **Total** | **168** | **7,488** | **336** |

This table covers the first three registered studies. The two later
studies measured different work and are described below.

The initial pilot is excluded. The [first panel](kernel/results.json)
ran 480 unprivileged applications and offered 5,505,024 guest frames,
plus 5,046,272 host frames including warm-ups. Changing only the I/O
buffer from 4 to 64 KiB had opposite effects on different tools.

| Original program | Guest kernel | Guest kernel + userspace |
|---|---:|---:|
| Search | −9.09% | −1.85% |
| Sort | +5.43% | +0.97% |
| HTTP | −9.79% | −2.64% |
| PNG | −8.28% | −2.42% |

With single-message I/O, the original 19-instruction policy added 28.29%
kernel instructions and 19.41% host time when all records were valid.
With 90% of the records outside the contract it saved 17.66% and
27.02% respectively. This prompted the [second design](compact/PLAN.md)
with 10 instructions. Its fit, correctness checks and measurements are
separate from those of the original.

### Where the shorter policy pays

The second panel offered 19,464,192 guest frames and 14,598,144 host
frames including warm-ups. The 3,168 timed host observations reproduce
three methods, two I/O modes, eleven input groups and 48 rounds.
Timings include socket setup, attachment and locking where applicable,
transfers, validation and socket closure. Fixtures are prepared before
measurement. Every run checks the retained records and order.

The primary case wraps 16,384 access log lines from a local Nginx
run as telemetry. A level of status class plus one with threshold five
retains exactly 5,734 HTTP errors. The retained counts were 1,639 for
403, 2,457 for 404 and 1,638 for 503. The policy suppressed the other
10,650 records before delivery. This measures routing log records.
The server and its request processing are outside the timed interval.

| Single-message I/O, local log | Guest kernel | Native host time | Host 95% interval |
|---|---:|---:|---:|
| Short policy vs original | −8.33% | −3.13% | −5.99% to −0.92% |
| Short policy vs userspace only | **−14.60%** | **−16.15%** | −19.04% to −10.98% |

The first row met the registered criterion. All six kernel changes
were negative, ranging from −8.41% to −8.26%, and the upper host
interval endpoint was below zero. For each round we sum the four log
windows before computing change. Host intervals resample six-round
circular blocks 20,000 times. They describe variation within this run.

| Synthetic fraction outside contract | Kernel, short vs userspace only | Native time, short vs userspace only |
|---:|---:|---:|
| 0% | +16.86% | +15.21% |
| 10% | +13.33% | +8.07% |
| 25% | +6.50% | +4.75% |
| 50% | −5.93% | −16.34% |
| 75% | −17.36% | −25.10% |
| 90% | −24.07% | −28.50% |
| 100% | −28.62% | −34.04% |

The sign changes between the 25% and 50% test points. On streams where
most messages should be delivered, keep the cost of the extra check in
the budget. For the local log, batching and using the short policy cut
native time by 17.48% compared with batching alone. All other comparisons,
including per-release medians, are in [the second panel](compact/results.json).

## Revising the application runtime

The first timing study exposed slow cases. We [registered four
interventions](wide/PLAN.md), revised the native examples and refit
the writers. This step required human engineering. The model did
not invent the optimizations by observing timing samples.

* [Record scanning](wide/scanner.py) checks 16 bytes at a time with
  SSE2 when a whole window is available. A partial record already
  at the front of the input buffer needs no copy.
* [Signed sorting](wide/integer.py) tracks the bitwise OR of each
  key XOR the first key. A zero byte in that accumulator means the
  corresponding radix pass cannot change any row's position.
* [PNG encoding](wide/picture.py) defers Adler-32 reductions and
  computes CRCs eight bytes at a time. The stream uses the same
  lossless stored blocks.

The second host study compared 93 workflows with four implementations.
Two warm-ups and twelve measured rounds per case gave 5,208 observations,
4,464 after warm-up. Generation, compilation and answer checking were
outside the execution timer. Every answer was still checked. Both
compiler baselines used the **same recovered
C** for a given job. Their implementations do not contain all the
new algorithmic shortcuts. These ratios compare end products and
cannot identify a causal advantage for ML over a compiler.

| Reused panel | Revised faster than original | Median original / revised | Revised faster than GCC |
|---|---:|---:|---:|
| Search | 14 / 16 | 1.20× | 16 / 16 |
| Sort | 16 / 16 | 1.88× | 16 / 16 |
| HTTP | 8 / 16 | 0.997× | 16 / 16 |
| PNG | 16 / 16 | 1.86× | 16 / 16 |
| Tables | 6 / 16 | 0.993× | 1 / 16 |
| **Primary prompts** | **60 / 80** | **1.20×** | **65 / 80** |
| Larger replays | 5 / 5 | 1.10× | 4 / 5 |
| Two original reports | 1 / 2 | 1.03× | 2 / 2 |

### Six additional workflows

We froze the [new writer](wide/training.json) before selecting
[additional inputs](wide/DATA.md). The jobs exercise known operations
on different data. The ARM64 symbol index is input to an x86-64
executable. All six run with the same block size on each side of
their pairs, 4 KiB for sort and 64 KiB for the other jobs.

| Workload | Original / revised time | Guest kernel | Guest userspace | Guest combined |
|---|---:|---:|---:|---:|
| Search 466 Linux console logs | 1.16× | +1.110% | −3.200% | −2.522% |
| Sort 142,106 ARM64 symbol sizes | 2.24× | −1.182% | −37.743% | −31.759% |
| Summarize 8,192 new local HTTP responses | 1.13× | +0.001% | −4.295% | −3.088% |
| Invert and flip a 1,170 × 840 image | 2.37× | −1.709% | −39.186% | −31.443% |
| Annotate the symbol table | 0.96× | −0.579% | −5.519% | −4.237% |
| Count nonempty bodies in 6,702 successful responses | 1.28× | −0.246% | +0.111% | −0.076% |
| **Bundle** | **1.55×** | **−1.219%** | **−26.244%** | **−20.842%** |

The native symbol report got slower even though guest instructions fell.
The guest counter also saw more kernel work for search. The bundle is
dominated by sorting and image conversion. A workflow dominated by
another job could have a different result.

For each timed round $r$, add elapsed times across jobs $j$ before
forming the ratio. This answers the cost question for a user running
each job once. It weights expensive jobs more than a median of individual
ratios would.

```math
R_r =
\frac{\sum_{j=1}^{6} t_{r,j,\mathrm{baseline}}}
     {\sum_{j=1}^{6} t_{r,j,\mathrm{revised}}}.
```

| Baseline for the whole bundle | Median paired time ratio | Local 95% interval |
|---|---:|---:|
| Original predicted ELF | 1.548× | 1.499–1.653× |
| Recovered C, GCC | 1.995× | 1.817–2.094× |
| Recovered C, TinyCC | 2.816× | 2.677–3.121× |

The [registered bootstrap](wide/TIMING.md) used 20,000 draws with
circular blocks of three rounds. The guest analysis summed each type of
instruction over jobs before computing the paired change within each
boot. On each of the six releases the combined instruction count fell,
with release medians ranging from −20.87% to −20.72%. Kernel-only
changes ranged from −1.34% to −0.44%. Both parts of the registered
bundle criterion passed. [Per-workflow and release results](wide/results.json)

## From the first table results to a new implementation

In the second release, GCC beat our table programs on 15 of the
16 original comparisons. We kept those measurements and changed
the runtime, with bounded 16-byte tab searches, a two-digit table
for decimal output and a separate tail for short or split records.
Training on 384 single-operation files let the third writer compose
the existing steps and also select summary statistics and histograms.
The resulting [4,608 queries](table/predictions.json) include the
original 4,096. Rebuilding with two compilers gave 9,216 matching
checks. The new model was faster than GCC on 13 of the original
16 jobs. On all 31 eligible workloads the median job ratio was
1.342×, and the ratio of summed times was only 1.026×. Large jobs
weigh heavily in the latter measure. [Timing results including losses](table/README.md#linux-data-and-benchmarks)

## Starting from prompts in the guest

Each of six additional guests started with just the two trained
writers and a static supervisor as executable files. All 48 requested
files were generated inside Linux. All 42 CPU programs produced
the expected output, the six generated policies matched 98,304
decisions and six unsupported requests failed with an empty result.
No C toolchain ran inside these guests. The [initial inventory and
limits](boot/README.md) describe the prebuilt components.

For the eight successful generation intervals per boot the median
kernel share of instructions was 98.38%. The [next measurement](bulk/README.md)
changed the number of launches for one fixed 256-file job. It
held the prompt order, policy, coefficients, image identities and
final file count constant. The confined batch predictor and its
individual outputs require `no_new_privs` and seccomp. All 4,608
programs and their C sources were unchanged under this new writer.
Compared with size one, the paired size-256 host time changed by
−92.90% (local 95% block interval −93.39% to −92.45%). All six
release medians showed a reduction in kernel instructions. The
median change across releases was −92.33% for kernel instructions,
−2.81% for userspace and −89.30% combined. These numbers cover
file creation and digest-checked export, with executable tmpfs on
the host. This saves Linux work by changing how the application
uses the kernel. The underlying kernel image stayed fixed in each pair.

## What would change our conclusion?

**Practical use.** Choose a supported request, generate the file,
check its decoded meaning and output on independently specified data,
then reuse the verified file. Cache a known program if it already
exists. Recheck local workload proportions and admission rates before
enabling a filter for performance.

**Scientific limits.** All runs are from one environment. The fresh
workloads come from this repository and a local server. Repeated boots
and shuffled orders do not substitute for independent hardware,
organizations or workloads. The runtime and the language are designed
together. The table label generator and writer share structural
assumptions. The behavioral checks, system utilities, compiler rebuilds
and separate readers reduce the chance of a shared error, but they
cannot establish correctness on every possible input.

**Open test.** Before claiming a general-purpose programming system,
freeze a language with new operations and independent reference
implementations, collect unfamiliar prompts and measure unsupported
requests, human interventions and failure costs. For a compiler
comparison, give the compiler equivalent optimized algorithms, measure
incremental and cached builds, and include model preparation and
verification costs over realistic reuse counts. The current experiment
supports fast generation and recovery of a defined set of Linux tools.
It leaves those broader questions open.
