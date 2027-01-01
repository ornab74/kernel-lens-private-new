# Create up to 256 Linux programs in one native call

Write one short grayscale request per line. [Proof Batch](proof-batch)
returns a standard tar archive. Inside it are independent x86-64 Linux
programs, each with a 16-pixel loop and a one-pixel function for any
leftovers. There is no per-request C source, assembler, linker, Python
runtime or network call. You can recover the C from any of the programs
after generation.

**Measured result.** One call handling 256 programs achieved a 73.08×
paired creation speedup over 256 calls to the same writer. After we
saved, checked and ran each program individually, the speedup was
1.74×. [See the timing breakdown](#what-gets-faster).

| Input | Output |
|---|---|
| [Four prompts](example.txt) | [Four executables in one archive](example.tar) |
| [Original grayscale ramp](../lab/example/ramp.u8) | [First result](expected-001.u8) · [Second](expected-002.u8) · [Third](expected-003.u8) · [Fourth](expected-004.u8) |
| [First executable](../lanes/example-vector) | [Recovered C](../lanes/pixel.c) |

## Try the complete experiment

Open [Word Writer](../studio/Word-Writer.html) offline and expand
**Create a batch of up to 256 programs**. Edit the four examples or
paste your own list. Save the list, writer and archive to reproduce
the result on Linux.

In a trusted checkout on Linux x86-64, run the following.

```sh
cd binary-first/batch
sh demo.sh
```

The demo checks file digests, reproduces the archive, extracts the
programs into a new directory and checks all 256 outputs for each
program. If your download removed the execute bit, use
`chmod +x proof-batch` first.

To make your own collection, start in the same directory.

```sh
work=$(mktemp -d ./many-filters-XXXXXXXX)
printf '%s\n' 'invert' 'halve then add 37' 'subtract 65 then double' |
  ./proof-batch > "$work/programs.tar" &&
  tar -tvf "$work/programs.tar" &&
  tar -xf "$work/programs.tar" -C "$work" &&
  "$work/filter-002" < ../lab/example/ramp.u8 > "$work/pixels.u8" &&
  od -An -tu1 -N16 "$work/pixels.u8"
```

The second program should produce `37 37 38 38 39 39 40 40 41 41 42 42
43 43 44 44` first. The files process raw, uncompressed unsigned bytes.
For an optional source review, run
`python3 -B ../lanes/review.py "$work/filter-002"`.

The [prompt vocabulary](../words/README.md) permits up to four steps,
joined by `then`. There are 15 command words and 17 optional context
words. Lines must have 1 to 511 ASCII bytes and the last newline is
optional. The writer buffers the complete batch before it emits any
bytes. Empty lines, invalid instructions, a 257th prompt or an
out-of-range number return status 2 with no archive. An input or output
device failure returns status 1. Always check the exit status. A device
can fail partway through a write.

## What the 8,452-byte writer learned

The earlier [prompt writer](../words/README.md) predicts scalar
instruction bits. The [second model](../lanes/README.md) maps those
instructions to packed arithmetic. Launching the two writers in sequence
requires two Linux processes per program. The new writer composes their
predictions before it receives a prompt.

Suppose the text model sends argument bits to scalar positions selected
by $p$. The vector model reads those positions using selectors $q$.
Extend the input with the constants one and zero. Extend the scalar
selectors to keep those constants fixed. After aligning the byte and
bit order, substitution gives

$$
s_i=x_{p_i}, \qquad v_j=s_{q_j}=x_{p_{q_j}}.
$$

This identity is exact for the fitted family of projections. It lets
us compute each output bit's dependency once. The [composition
code](compose.py) also checks whether a whole byte is constant or an
unchanged copy of the operand. For a numeric command the learned result
contains one copy in the scalar body and four consecutive copies in
the packed body. One operand byte $n$ becomes the 32-bit word

$$
w=n(1+2^8+2^{16}+2^{24}).
$$

For `add 37` the result is `25 25 25 25` in hexadecimal. There are
no carries between bytes because $n$ is at most 255. Fitting and
composition happen once. Each user request only needs the two
precomputed patterns, their lengths and the operand locations.
The model builder verifies every command spelling with every possible
legal number before accepting these substitutions.

An LLM supplied the training bytes, model construction, finite parser,
archive protocol and [891 bytes of native instructions](packager.py).
The machine code copies the fixed parts, writes the numerical fields,
computes the archive metadata and emits the entire collection. No
input string becomes a file path. The fixed output names are
`filter-001` through `filter-256`, with one regular file per line.
The maximum output is 394,240 bytes. Each member has a 512-byte POSIX
header and two 512-byte data blocks. Two zero blocks end the archive.
All header checksums, file sizes, modes and padding are deterministic.

## Evidence

[Plan](PLAN.md) · [Fitted model](model.json) · [Checks](validate_batch.py)
· [Result](evidence.json) · [Timing plan](TIMING.md)

| Prompt set | Archives | Programs checked | Unique functions | Verified output bytes |
|---|---:|---:|---:|---:|
| Earlier text writer | 24 | 6,143 | 4,609 | 2,664,384,961 |
| Additional combinations | 32 | 8,192 | 8,192 | 3,553,091,584 |
| **Total** | **56** | **14,335** | **12,801** | **6,217,476,545** |

Every program matched the two original native writers byte for byte.
The independent reader recovered the expected scalar and packed
operations. We ran every member on 433,727 bytes drawn from two full
ramps, a channel of the GUI screenshot and 15 more samples. A separate
check used the system tar utility to extract and run a full group of
256 files. All 513 valid boundary checks passed. All 588 invalid
batches were refused and both device errors were reported.

The 8,192 additional functions use known verbs and arithmetic. The
study tests whether the composed writer preserves their meaning on new
combinations. It says nothing about general language understanding or
creating a complete operating system from prompts.

## What gets faster?

We took 32 distinct groups of 256 requests from the new sample and
repeated them in five rounds for each of five approaches. Every
approach had to return the **same 256 files in the same order**.
The benchmark ran on one pinned logical CPU of an Intel Xeon Platinum
8573C with Python 3.12.14, NumPy 2.3.5, memory-backed files and no
system guests running.

Creation ends when all executable byte strings are available in
memory. The timer includes receiving and splitting the archive.
Verification then checks the archive, confirms the expected bytes,
decodes both arithmetic functions, saves each program, checks its
contents, starts it and compares 271 output bytes. Every approach
had the same file checks and separate program launches. In total
we created and verified **204,800 programs** for **8,192 distinct
functions**.

| Approach | Writer launches | Create 256, median | Through verification, median | Through verification, p95 |
|---|---:|---:|---:|---:|
| Original text → vector pipeline | 512 | 172.45 ms | 354.37 ms | 437.32 ms |
| Fused writer, one request per call | 256 | 128.76 ms | 316.48 ms | 362.39 ms |
| Fused writer, 16 requests per call | 16 | 9.14 ms | 197.34 ms | 248.22 ms |
| Fused writer, 256 requests per call | 1 | **2.10 ms** | 183.90 ms | 217.92 ms |
| Same fused model in a resident Python process | 0 | 2.69 ms | **181.43 ms** | 218.42 ms |

The main comparison changes only the number of calls to the same
native writer. For each group and round we divided the time for
256 calls by the time for one call. We took the median within each
group, then the median across groups. These paired results differ
from dividing the separate medians in the table. We resampled 32
whole groups 40,000 times with the same draws for both endpoints.
We used 1.25% per tail for two comparisons.

| Endpoint | Median paired speedup | Interval | Required lower bound | Groups favoring one call |
|---|---:|---:|---:|---:|
| Creation in memory | 73.080× | [62.093, 90.644] | 10× | 32 / 32 |
| Through verification | 1.738× | [1.678, 1.766] | 1.10× | 32 / 32 |

At the median batch duration, the writer produced **122,150 programs
per second** in memory. That is 8.19 microseconds per program when
amortized across a full group. With verification the corresponding
rate was **1,392 programs per second**. A user waiting for one program
cannot assume the amortized cost of a full batch. The numbers also
exclude disk durability, transport to a client, model preparation
and time waiting for other requests.

The resident library is an important check on the interpretation. It
uses the same fused rules, starts no writer process and returns raw
files without tar metadata. Its median through verification was
slightly better than the native batch. That difference was descriptive.
The primary test measures amortizing calls and framing. It does not
compare the ML model with a compiler or prove learning caused the
speedup. The archive changes the creation cost dramatically while
individual execution and validation still dominate the full workflow.

[Timing protocol](TIMING.md) · [Code](time_batch.py) · [All 800 measurements](observations.json) · [Computed statistics](speed.json)

## Verification tools

The [standalone checker](../check/README.md) compares the complete
archive with one expected brightness curve per program in one Linux
process. Run `sh ../check/demo.sh` for an example with two deliberately
swapped curves. It requires no extraction, Python or compiler.

Use Python 3.11 or newer, NumPy and an executable temporary directory.
The full run starts tens of thousands of processes. It compares the
results with the published measurements and refuses to replace them.

```sh
python3 -B packager.py
python3 -B -m unittest test_batch
python3 -B time_batch.py verify
TMPDIR=/dev/shm python3 -B validate_batch.py
```
