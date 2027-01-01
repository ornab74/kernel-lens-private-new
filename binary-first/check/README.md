# Check 256 programs before running any of them

[Word Writer](../studio/Word-Writer.html) · [Linux checker](proof-check)
· [Direct byte writer](checker.py) · [Python reference](reference.py)
· [Plan](PLAN.md)

Writing 256 programs took [about two milliseconds](../batch/README.md#what-gets-faster).
How much of the checking can happen in one call too?

Give `proof-check` the set of brightness values you expect from each
filter, followed by the archive. It reads the files, checks the two
implementations in each one and compares all 256 input levels with
each requested result. The checker never loads a filter as code.
You can do this before extracting a single file.

## Try it

From a trusted checkout on Linux x86-64, run `sh demo.sh` in this
directory. The example pairs four prompts with four expected curves.
All four must pass. The script then swaps the first two requested
curves. This time the check must fail. No compiler or Python is needed.

To try your own, save [Word Writer](../studio/Word-Writer.html), open
it offline and expand **Create a batch of up to 256 programs**. Write
one prompt per line. Select **Download archive**, then expand
**Check every program before running it**. Save **Expected curves** and
**Linux checker** in the same directory. On Linux x86-64 verify the
checker against [its digest](SHA256SUMS) and run

```sh
chmod +x proof-check
cat curves.u8 filters.tar | ./proof-check && echo 'All curves matched'
```

The checker writes nothing. Status 0 means agreement, 2 means rejection
and 1 means a read error. Treat every other exit as a failed check.
A digest saved with a file can detect accidental changes. Use a trusted
checker and an independent specification when accuracy matters.

### An example you can work out by hand

For `halve then add 37 then invert` the first four expected bytes are
218, 218, 217 and 217. The last two are both 91. All the requested
values, including those between the endpoints, fit in 256 bytes.
Here is how to supply the formula independently of the text reader.

```sh
out=$(mktemp -d)
python3 -c 'import sys; sys.stdout.buffer.write(bytes(218-x//2 for x in range(256)))' > "$out/expected.u8"
printf 'halve then add 37 then invert\n' |
  ../batch/proof-batch > "$out/program.tar" &&
  cat "$out/expected.u8" "$out/program.tar" | ./proof-check &&
  echo Matched
```

For a batch, concatenate one raw curve per prompt in the same order.
There are no separators. The page's [reference calculation](../studio/expected.js)
reads the original words independently of the learned encodings. An
incorrect interpretation can still be shared by both approaches.

## How the checker works

The LLM wrote the Linux x86-64 instruction bytes directly. The file has
569 instruction bytes and is 43,496 bytes including ELF headers, page
alignment and read-only tables. Its only system calls are read on
standard input and exit. Instructions and input occupy separate mappings.

1. For $n$ programs the only allowed message size is
   $256n+1536n+1024$ bytes, with $1\leq n\leq256$. The first term
   gives the requested curves, the second gives the archive records
   and the third gives the two terminating zero blocks.
2. Each record contains a 512-byte USTAR header and two 512-byte
   data blocks. Read operation tags and operands at bounded positions
   in the scalar function. Each selects one of 513 rules, three fixed
   operations or two families of 255 positive operands. Accept one to
   four operations.
3. Construct the expected file in scratch space from those rules.
   Check the fixed loop, scalar function, packed SSE2 function, header
   lengths, archive name, permissions, checksum and every padding
   byte. A correct scalar function with an inconsistent packed path
   fails. No arbitrary instructions or file names are allowed.
4. Start with $C_0(x)=x$. For operation $g_i$ replace each table entry
   with $C_i(x)=g_i(C_{i-1}(x))$. Compare the resulting 256 bytes to the
   supplied curve. Different programs for the same function may pass.
   Two inversions and four inversions both implement the identity.

### A single ramp covers 510 operations

Let $R(j)=\min(255,\max(0,j-255))$. Every addition or subtraction
needs only an address inside the same read-only ramp.

$$
A_k(x)=R(255+k+x),\qquad S_k(x)=R(255-k+x)
$$

Both indices stay between 0 and 765. The implementation uses 768
bytes for the shared ramp. Storing each of those 510 functions
separately would require 130,560 bytes.

The arithmetic argument relies on the instruction definitions. In
particular, a packed right shift acts on two bytes at once. The
halving operation clears the low bit of **both** bytes before shifting
the pair. A 1 in the upper byte's low bit could otherwise become a
128 in its neighbor. For two input bytes $a,b$, the masked word is
$2\lfloor a/2\rfloor+512\lfloor b/2\rfloor$. Shifting that word right
by one yields exactly the two independent halves.

## Evidence

The [plan](PLAN.md) preceded [the checker and validation code](https://github.com/ornab74/kernel-lens-private-new/commit/4b8bd56).
The [result file](evidence.json) records the ordered group hashes.

| Cases | Independent check | Execution evidence |
|---|---|---|
| All 513 operations | Native and Python agreed | 131,328 scalar bytes and 537,919,488 packed bytes |
| Earlier 14,335 requests | Both accepted all 56 archives | [Original execution record](../batch/evidence.json) |
| 8,192 additional distinct functions | Both accepted all 32 archives | 33,677,312 bytes from 8,192 fresh processes |
| All 256 batch sizes | Both accepted each size | Checked without running members |
| One known 2,816-byte message | Both rejected each of 22,528 single-bit changes | Checked without running members |
| Boundary, framing and order | Both rejected 1,536 boundary cases and 19 other malformed or mismatched messages | Checked without running members |

For each individual packed operation we varied all 65,536 ordered
neighbor pairs at each of eight aligned positions. Moving through all
pairs in a different order at each position exercises nonuniform vectors.
It does not exhaust all $256^{16}$ inputs to a vector or every possible
interleaving of system calls. These experiments check specific layouts
on one host. They do not formally verify the processor, operating system,
checker, model or user's intent.

## How long did generation and checking take?

**For 256 programs, the native verifier helped. For one, the resident
Python reader was faster.** Each method began with exactly the same
text, called the same native writer and received the entire archive.
The first two checked the same bytes and curves in memory. The third
also saved, reopened and executed each program, verifying every byte
of a 4,111-byte response. All three had prepared curves available.

| Endpoint | One program, median | 256 programs, median | 256 programs, p95 |
|---|---:|---:|---:|
| Create and check in resident Python | **1.427 ms** | 11.012 ms | 14.551 ms |
| Create and check in a new native process | 1.624 ms | **3.222 ms** | **4.535 ms** |
| Native check plus files and execution | 2.054 ms | 157.375 ms | 197.775 ms |

On 32 groups of 256 programs, the median paired speedup for creation
and checking was **3.421×** with a 95% interval of **3.307× to 3.627×**.
All 32 groups favored the native checker. The lower endpoint exceeded
the required 1.10×. At the median duration, that is roughly **79,452
generated and statically checked programs per second**. Including
files and execution, the corresponding figure is **1,627 per second**.
The second rate includes additional work. A static comparison leaves
the loader and stream behavior untested.

We measured 8,192 distinct functions. Each group also contributed its
first member to a separate single-request measurement. There the
paired ratio was 0.597×. Only 3 of 32 groups favored the native process.
Across five randomized rounds, the study checked 123,360 programs and
ran 41,120 of them. Response checks covered 169,044,320 live output bytes.

For the primary ratio we divided the Python time by the native time
within matched group and round. We used the median of five ratios
for each group, then the median of those 32 values. The interval uses
40,000 resamples of whole groups. Ratios of the unpaired medians
shown above can differ from the paired estimates.

We pinned the trial to one logical CPU on an Intel Xeon Platinum
8573C and ran no QEMU system guests during measurement. It used Linux x86-64,
Python 3.12.14, NumPy 2.3.5 and memory-backed files. Calls, input
transfer and exits were timed. Training, computing specifications,
durable storage and waiting for enough requests to fill a batch were
excluded. The previous batch experiment used different tasks, checks
and test streams. Its times cannot serve as a matched control here.

[Timing code](time_check.py) · [960 raw measurements](observations.json)
· [Recomputed statistics](speed.json)

## Reproduce

Use Python 3.11 or newer, NumPy and an executable temporary filesystem
for the full experiment. The first three commands need only the
standard library. The final command executes tens of thousands of tests.

```sh
python3 -B checker.py
python3 -B -m unittest test_check
cat ../batch/expected-00?.u8 ../batch/example.tar | python3 -B reference.py
python3 -B time_check.py verify
python3 -B validate_check.py
```
