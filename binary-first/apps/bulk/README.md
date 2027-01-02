# 256 Linux programs in one confined invocation

[Before the run](PLAN.md) · [Fitted model](model.json) · [Validation](validation.json) · [Schedule](schedule.json) · [Raw observations](observations) · [Results](results.json)

On our pinned Linux host a 256-program job took **5.26 ms** in
one launch, including the time to check every file against its
registered digest and save each executable. Launching the exact
same writer 256 times took **73.78 ms**. The paired time reduction
was 92.90%. A second study on six releases measured **92.33% fewer
guest kernel instructions** for this job.

The programs and algorithm did not get faster here. We changed
how often we asked Linux to start a process, open and truncate
an input file, install a policy, transfer the data and wait for a
child to finish.

## Try the checked exporter

Run from `binary-first/apps` in a trusted checkout on x86-64 Linux.
Use a fresh writable location that permits execution.

```sh
set -eu
work=$(mktemp -d)
printf '%s\n' 'column 2 | plus 0 | stats' \
  'column 2 | divide 64 | histogram' \
  'column 2 | at least 4096 | count' > "$work/tasks"
python3 -B -m bulk.write "$work/tasks" "$work/jobs" --sources
cat "$work/jobs/manifest.json"
gzip -dc table/symbols.tsv.gz > "$work/input.tsv"
"$work/jobs/app-001" < "$work/input.tsv"
"$work/jobs/app-002" < "$work/input.tsv" > "$work/histogram"
"$work/jobs/app-003" < "$work/input.tsv"
```

Each request uses the [six-mode table grammar](../README.md#what-you-can-ask-for).
Use one ASCII request per line and a final LF. The limits are 256
requests, 1 MiB in total and 128 operations per request. The
[exporter](write.py) checks the writer digest, decodes every program
and requires that the original requests match in order. A malformed
batch or unexpected image fails before the directory is created.
Existing directories are refused. Check for success and a complete
manifest before using any files. A filesystem error can leave
partial output. `--sources` recovers standalone C for inspection.
No C toolchain is needed for these commands.

### Only the numerical writer

```sh
./bulk/proof-batch < "$work/tasks" > "$work/images"
wc -c < "$work/images"
```

This produces 13,824 bytes, three consecutive ELF files of 4,608 bytes
each. This raw stream has no index or signature. Use the exporter for
checked individual files. Discard the stream on any error.

## What changed in the predictor

[The builder](train.py) refits the 23 coefficient matrices from the
384 single-operation examples used by the [third writer](../table/README.md).
The complete data region must match that predictor. A 13,328-byte
static position-independent Linux program loads the prompts into one
buffer and writes the predictions into another. For each operation
it evaluates the learned affine byte mapping using SSE2. The parser
accepts only complete requests and writes nothing until all succeed.
This removes interpreter and compiler startup from the generation
path. It retains hand-designed runtime bytes, vocabulary and output
structure.

Before reading any prompt the new writer installs the same 15-instruction
seccomp filter as the generated programs. It can read descriptor 0,
write descriptor 1 and exit. Failure to install the policy stops
processing. The [validator](validate.py) checks `NoNewPrivs`,
`Seccomp` and the additional filter count while the child is waiting
for its input. The parent still controls the descriptors and all
storage decisions. This restriction applies to the native process.
It does not confine the Python exporter or validate the caller.

## Correctness before timing

Each of 18 full batches contains 256 entries from the established
table study. The checker requires exact equality of each executable
and recovered C digest to the published files. It runs each executable
and compares status and bytes with the arithmetic reference.

| Check | Result |
|---|---:|
| Distinct executables, recovered C files and correct executions | 4,608 of each |
| Invalid batches with status 2 and no output | 251 |
| Wrong output streams refused before saving | 6 |
| File and source pairs checked on disk at sizes 1, 16, 255 and 256 | 528 |
| Existing destination directories refused | 4 |

The exact C files had already been [rebuilt by two compilers](../table/README.md#how-much-was-checked).
The extra batch validation checks the same programs and source bytes
through a different writer. These are repeated cases and add no new
test prompts to that count.

## Native Linux time

The [measurement supervisor](measure.c) starts with a fixed set of
256 published prompts selected with seed 1928431. Each of the four
original output modes contributes 48, and each new mode contributes
32. The selection and order are identical in all three arms. The
[driver](bench.py) uses the same file and seccomp policy for every
invocation. The size-one baseline launches that writer once per file.

1. **Generate.** Open one output stream. For each group, write its
   prompts to a temporary input, rewind it, fork, set up descriptors,
   execute the confined writer, wait, check status and close the input.
   Check the final byte count and close the stream.
2. **Check and save.** Read each complete file from the stream,
   check its SHA-256 against the digest for that position, create an
   individual file, write its data, set executable permissions and
   close it. The supervisor checks for an exact end of stream.
3. **Clean up outside the measurement.** Remove that arm's temporary
   files before starting the next arm. Prompt selection, fitting,
   supervisor build, source recovery and worker execution are outside
   both intervals.

The timed digest path requires previously published references.
It measures a reproducible job with known answers. The Python
exporter above can also handle fresh requests. It decodes each
file and optionally creates C, so its time will differ. These are
memory-backed file operations with no durable disk flush.

| Programs per launch | Launches | Generate | Check and save | Total | Paired total change |
|---|---:|---:|---:|---:|---:|
| 1 | 256 | 69.681 ms | 3.772 ms | 73.776 ms | reference |
| 16 | 16 | 6.258 ms | 3.185 ms | 9.415 ms | −88.06% |
| 256 | 1 | 2.154 ms | 2.998 ms | 5.256 ms | **−92.90%** |

Numbers in the first three time columns are separate medians.
The total is computed within a run before taking its median.
The last column is the median of paired percentage changes across
36 retained rounds, following six warm-ups. Both group sizes won
36 of 36 total comparisons. The 95% circular block intervals are
[−88.87%, −86.91%] for size 16 and [−93.39%, −92.45%] for size
256. The [analysis](results.py) takes 20,000 draws of six-round
blocks from the same pinned CPU on a Xeon Platinum 8573C running
Linux 6.18.64. These intervals describe that run. They cannot bound
variation across other machines. With one launch, checking and saving
already takes more time than making the stream.

## What changed inside Linux

Each disposable guest boots with a static supervisor and the trained
writer as its only two executables. The builder checks that none of
the complete 256 target files already occurs in the initial image.
An unprivileged child runs all six permutations of the group sizes
once each. The first permutation rotates across releases. The
instrumented, one-vCPU QEMU runs use the [existing address-based
instruction counter](../../../kernel-system/tools/counter.c). The
high-address count is a proxy for guest kernel work. The combined
count adds guest userspace. Neither is native elapsed time.

| Linux | Kernel, 16 | Combined, 16 | Kernel, 256 | Combined, 256 |
|---|---:|---:|---:|---:|
| 6.12.100 | −86.94% | −84.10% | −92.37% | −89.35% |
| 6.12.122 | −86.87% | −84.01% | −92.28% | −89.23% |
| 6.12.123 | −86.88% | −84.01% | −92.30% | −89.25% |
| 6.12.124 | −86.90% | −84.03% | −92.28% | −89.24% |
| 6.13.12 | −86.97% | −84.14% | −92.41% | −89.40% |
| 6.14.11 | −87.11% | −84.31% | −92.53% | −89.56% |
| **Median** | **−86.92%** | **−84.07%** | **−92.33%** | **−89.30%** |

Each row compares the sum of both intervals in each round with the
same round's size-one arm. The guest study verified 27,648 file exports
over 228 counter intervals including 12 controls. The native run
verified 32,256 exports including warm-ups. Both reuse the same
256 distinct files. In the size-256 arm the median kernel change
for generation alone was −96.92%. For checking and saving alone it
was only −0.48%. The total userspace instruction change was −2.81%.
The large gain is consistent with avoiding repeated process launches.
This experiment changes several fixed costs at once and cannot isolate
individual syscall costs.

All six releases had a negative median change in total kernel work,
and the upper bound on paired native elapsed time was below zero.
The [registered criterion](PLAN.md) passed for this precise workload.
There was no change to the installed kernel or to system-wide policy.
