# Faster table reports from the same operations

[Try the current writer](../README.md#what-you-can-ask-for) · [Studio](../Studio.html) · [Plan](PLAN.md) · [Host schedule](TIMING.md) · [Raw timings](host.json.gz) · [Results](results.json)

## What changed

The [second release](../wide/results.json) beat the C equivalent built by
GCC on only one of 16 primary table queries. It scanned a full row for
a newline, then advanced one **byte** at a time to find a tab. The
median symbol name in the first symbol table has 20 bytes. That leaves
substantial parsing work even when a query has only two operations.

The third release keeps the trained sequence layout and 64 KiB block
boundaries. It scans for tabs in complete 16-byte SSE2 windows. A
short tail uses explicit byte limits. Two-digit decimal conversion
replaces repeated division by ten for the per-row results. Only the
bytes up to the logical cursor are written. A separate path handles a
number that crosses the end of an output buffer. The same per-process
seccomp policy is installed before input.

The [writer](proof-table) is a 13,328-byte Linux x86-64 executable.
Its [fit](train.py) used 384 one-operation programs and 23 response
matrices. The label builder supplies a hand-designed runtime and
six terminal actions. The trainer verifies that the learned operand
mappings for existing operations are unchanged. Inference uses the
same native numerical predictor as the two earlier versions. The
training programs, Python and C are absent from that path.

### Why the quotient is exact

The per-row value $x$ is an unsigned 32-bit integer. The runtime uses

```math
q=\left\lfloor\frac{1374389535\,x}{2^{37}}\right\rfloor,
\qquad r=x-100q.
```

The multiplier is the ceiling of $2^{37}/100$. Its rounding error
is 0.28, so the increase over $x/100$ is at most $0.28/32=0.00875$.
The greatest fractional part of $x/100$ is 0.99. The floor therefore
cannot change. The product fits in 63 bits, and the remainder indexes
one of exactly 100 two-digit strings. This argument applies to unsigned
32-bit values. The 64-bit totals use a separate conversion routine.

### Two new outputs

A `stats` operation emits count, total, minimum and maximum in one row.
For no survivors it emits `0`, `0`, `-` and `-`. A `histogram` emits the
key and its 64-bit frequency for each nonempty bin in numeric order.
A fixed 512 KiB zero-filled array bounds storage. The array occupies
virtual memory in the new executable even when the query uses another
mode. It does not add half a megabyte to the file. Only values from
0 through 65,535 after the last transformation are valid histogram
keys. The worker returns 2 on an invalid key or an overflowing counter.

For example, run this from `binary-first/apps` in a trusted checkout.
It computes the HTTP status distribution of all 16,384 local requests.

```sh
set -eu
work=$(mktemp -d)
printf '%s\n' 'column 1 | plus 0 | histogram' | ./table/proof-table > "$work/status"
python3 -B app.py read "$work/status"
python3 -B app.py recover "$work/status" "$work/status.c"
gzip -dc inputs/requests.tsv.gz > "$work/requests"
chmod 700 "$work/status"
"$work/status" < "$work/requests"
```

The output is

```text
200	4096
201	2457
202	1639
204	2458
403	1639
404	2457
503	1638
```

The [statistics example](stats/prompt.txt) and the [histogram example](histogram/prompt.txt)
each include the prompt, little-endian ELF, input, reference output and
standalone C. The [reader](reader.py) checks the complete runtime digest
after decoding the column definition, output mode and variable-length
instructions. Earlier modes retain exactly the previous source text
apart from the provenance line.

## How much was checked

| Check | Observation |
|---|---:|
| Distinct held-out executable files and matched results | 4,608 / 4,608 |
| Original queries retested | 4,096 |
| Additional `stats` programs | 256 |
| Additional `histogram` programs | 256 |
| Rejected requests | 246 |
| Compiled C executions for the query panel | 9,216 / 9,216 |
| Extra input contracts across three implementations | 117 × 3 |
| Expected write errors | 6 |
| Rejected modifications to invariant bytes | 28 |

The two new sets adapt a deterministic subset of the original queries.
The histogram set includes a final mask to keep keys within the declared
range. If all 128 positions were already occupied it replaces the last
step. All test columns and numeric operands are disjoint from the
training ones. Only 130 statistics queries and 162 histogram queries
had surviving records. The rest test empty output behavior. Dedicated
checks fill every bin, exercise the 65,535th column, cross a 64 KiB
block, test 1 MiB records, cover long decimal strings and accumulate
500,000 instances of the maximum unsigned 32-bit value. These are finite
tests of the implementation. See [predictions](predictions.json),
[recovery checks](verification.json) and [the separate awk comparisons](external.py).

## Linux data and benchmarks

The additional [input](symbols.tsv.gz) contains 395,561 rows from
the archived Linux `broadbase` build. The columns are symbol name,
byte length and source line number. The index spans built-in and module
code. The sum of symbol lengths is not the size of a kernel on disk.
An independent `awk` implementation agreed on each of the ten
new workflows. For example `column 2 | plus 0 | stats` gave

```text
395561	100662124	2	31975
```

The schedule included 4,023 process executions, with 3,576 retained
after warm-up. The output check for **every** process was outside the
timer. File I/O and process startup were inside. Compiler baselines use
the same C generated by the reader. The program implementations may
differ substantially. In particular the C compiler can optimize known
arithmetic constants, while the table writer predicts a sequence of
individual operations in prompt order.

| Cohort | New vs second | New vs GCC -O2 | New vs GCC -O3 native | New vs TinyCC |
|---|---:|---:|---:|---:|
| 16 original prompts | 1.448× (16/16) | 1.393× (13/16) | 1.361× (13/16) | 1.740× (16/16) |
| 5 other existing reports | 1.438× (4/5) | 1.508× (5/5) | 1.446× (5/5) | 1.797× (5/5) |
| 4 new common operations | 1.381× (4/4) | 0.935× (1/4) | 0.945× (1/4) | 1.248× (4/4) |
| 6 new aggregate reports | unavailable | 0.893× (2/6) | 0.922× (2/6) | 1.164× (6/6) |
| **Median across eligible jobs** | **1.412× (24/25)** | **1.342× (21/31)** | **1.307× (21/31)** | **1.616× (31/31)** |

Each cell gives the median paired baseline time divided by third
release time, then the number of faster jobs. On the primary comparison
with the second release the descriptive 95% block bootstrap interval
was **1.404–1.485×**. The predeclared local improvement criterion passed.
The one loss against the second release was the short response-count
query, at 0.886×.

### How long to run all of them?

The answer changes when large jobs carry more weight. We added all
eligible execution times in each round and formed one paired ratio per
round. These local intervals use 20,000 resamples of four-round blocks.

| Baseline | Jobs | Ratio of summed times | Local 95% interval |
|---|---:|---:|---:|
| Second release | 25 | 1.381× | 1.363–1.407× |
| GCC -O2 | 31 | **1.026×** | 1.009–1.055× |
| GCC -O3 -march=native | 31 | 1.030× | 1.023–1.048× |
| TinyCC | 31 | 1.453× | 1.429–1.490× |

The new writer won many of the smaller comparisons and lost seven of
the eight additional jobs based on the full 395,561-row table to GCC.
It also lost the long original `pipe-7` query at 0.374×. These losses
explain why 21 wins and a 1.342× median produce only a modest advantage
for the full bundle. The result is workload-specific. The tests cannot
isolate the contributions of each runtime change or demonstrate a
general advantage for a model over a compiler.
