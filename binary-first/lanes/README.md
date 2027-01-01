# Learning a 16-pixel program from pairs of binaries

A prompt produces a 525-byte Linux program. A second model reads
that file and produces an 826-byte program with the same output.
The new program works on 16 pixels per call wherever possible.
You can recover the C for both loops from its bytes after it runs.

- [The input program](../words/example-filter) and [the output program](example-vector)
- [The fitted writer](proof-lanes), [the 19 training pairs](pairs.txt) and [the bit rules](model.json)
- [The recovered C](pixel.c) and [the independent reader](review.py)

## Try it

Start with [Word Writer](../studio/Word-Writer.html) in a browser.
Select **16 pixels · SSE2** and click the bit marked **128**. Watch
the gold bytes, the prompt, the preview and the recovered C change
together. The [browser guide](../studio/README.md) covers downloads.

Use a trusted copy in a writable folder on Linux x86-64.

```sh
cd binary-first/lanes
sh demo.sh
```

This checks the supplied files, runs two native generators in
sequence, checks both results byte for byte, runs the final program
on a grayscale ramp and compares all 256 values. The demo shows
where it saved the result. Neither generator invokes another program.
The reader is optional.

Here is the complete path for a different request. Use a fresh
directory so that a previous run cannot be mistaken for this one.

```sh
work=$(mktemp -d ./wide-filter-XXXXXXXX) &&
printf 'halve then add 165 then invert\n' |
  ../words/proof-words > "$work/scalar" &&
./proof-lanes < "$work/scalar" > "$work/filter" &&
chmod 700 "$work/filter" &&
"$work/filter" < ../lab/example/ramp.u8 > "$work/pixels.u8" &&
od -An -tu1 -N16 "$work/pixels.u8"
```

The first sixteen output values are
`90 90 89 89 88 88 87 87 86 86 85 85 84 84 83 83`. To inspect what you just ran, use the following
command in the same shell.

```sh
python3 -B review.py "$work/filter" --source "$work/pixel.c"
```

## A single change that reaches five locations

Take the [original text](../words/example.txt), `halve the brightness
then add 37 then invert`. The decimal constants 37 and 165 are
`00100101` and `10100101`. One toggled bit produces exactly five
changed bytes in the new file. Offsets begin at zero.

| Byte offsets | Before | After | Purpose |
|---|---|---|---|
| 517 | `25` | `a5` | Constant for up to 15 leftover pixels |
| 796–799 | `25 25 25 25` | `a5 a5 a5 a5` | Four copies for the packed addition |

At run time the packed instruction sequence replicates the four
copies across a 16-byte register. The arithmetic saturates at 255.
For this example each output is 255 minus the smaller of 255 and the
sum of the constant and half the input rounded down. The initial
constant 37 never causes saturation after halving. With 165, every
input from 180 through 255 becomes zero. This is a useful reminder
that a one-bit edit can alter the whole response curve.

[The test](test_lanes.py) computes the five offsets by comparing both
complete files. It also flips the low bit separately at every offset
of the original example. The reader rejects every singly altered
example, including a change in only one of the two implementations.
This is a consistency check for this format. It cannot establish
authenticity or the correctness of an arbitrary executable.

## What came from the model?

I supplied the machine-byte encodings in [the pairs](pairs.txt),
the host loop, the file format and the native prediction routine.
The symbols A through G group corresponding examples. The learner
receives two byte strings and a group identifier in each row. It
infers which scalar byte varies and how each bit of the vector body
depends on it. No instruction names are in the training data. Three
families have a fixed implementation and four have one variable byte.

For the variable families the four examples use decimal operands
85, 102, 120 and 128. Across those four rows, each of the eight input
bits has its own distinct column. We add one column of zeros and one
of ones. The hypothesis is that each output bit copies exactly one of
the ten columns. For a new unsigned byte $x$ define the two extended
bits $x_8=1$ and $x_9=0$. The model fits a selector $k_j$ for each
position $j$.

$$
k_j \in \{0,\ldots,9\}, \qquad
y_j(x)=x_{k_j}.
$$

Each selected bit is uniquely identified within this hypothesis.
Three rows could distinguish at most eight binary columns, so four
are necessary. Additional examples or a richer model would be needed
for numeric carry or conditional instruction selection. Fixed bits
are effectively a learned copy of the supplied example. The model
does not discover that packed arithmetic is useful. The paired examples
encode that design decision.

The [learner](lanes.py) fits the projections. The [packager](machine.py)
puts them into a 7,072-byte Linux executable containing 476 bytes of
native instructions. That file recognizes only the canonical scalar
grayscale format with zero to four operations. Addition, subtraction,
mask AND and mask OR use one byte each. Invert, double and halve are
fixed. The writer requires the expected length, header, stream routine,
operands and return. It does not run the file it reads. It exits
with code 2 and empty output for unsupported input, including a lookup
table or an already vectorized file. Output errors use exit code 1.

## What was checked?

[Plan](PLAN.md) · [Published experiment](validate_lanes.py) · [Result](evidence.json)

| Request set | Passed / requested | Distinct behaviors within set | Output bytes checked |
|---|---:|---:|---:|
| Every single fragment | 1,027 / 1,027 | 1,022 | 134,626,349 |
| Earlier exact curve writer | 15,210 / 15,210 | 15,210 | 128,418,030 |
| Earlier text writer | 6,143 / 6,143 | 4,609 | 51,865,349 |
| New compositions with other masks | 4,096 / 4,096 | 4,096 | 34,582,528 |
| **Total requests** | **26,476 / 26,476** | — | **349,492,256** |

The earlier tasks are compatibility checks. Repeated prompts can
describe the same function. None of the 4,096 new functions occurs
in the earlier catalogue, text test, single operations or previously
selected five- and six-operation challenges. This selection rules out
memorizing a complete answer from those sets. It permits reuse of
every operation family.

Halving needs care because SSE2 shifts pairs of bytes as 16-bit words.
Clearing the low bit of **each byte** before shifting prevents a bit
of a neighboring pixel from entering the result. The single-operation
test includes all 65,536 ordered pairs of neighboring byte values and
a 15-byte tail for each fragment. Separate runs check 144 file lengths
and layout combinations. All 533 invalid examples were refused and
a full output device reported failure. Recompiling the recovered C
for 88 distinct programs with GCC produced the expected 742,984
additional output bytes. GCC is a validation and timing control.

## Is creating the second executable worth it?

**Yes on the two largest inputs tested.** For a simple 4 KiB job we
could not resolve a difference. We timed 128 distinct text tasks and
128 other curve tasks. Each path started with an available request,
created a new executable, checked its bytes and ran it on 271 samples.
We then charged for one more use on the specified input. The clock
includes launching both writers in a pipe in the vector case.

For each task and round we divided the scalar total by the vector
total. We took the median over five rounds, then across tasks. Values
above one favor the vector path. Each bracket is a percentile interval
from 40,000 resamples of whole tasks. The per-tail probability is
0.003125 to allow for the eight primary comparisons.

| Bytes per use | Text ratio [interval] | Text tasks won | Curve ratio [interval] | Curve tasks won |
|---:|---:|---:|---:|---:|
| 4,096 | 0.985 [0.957, 1.026] | 57 / 128 | 1.004 [0.967, 1.050] | 66 / 128 |
| 65,536 | 1.029 [0.998, 1.100] | 78 / 128 | **1.063** [1.021, 1.130] | 91 / 128 |
| 437,552 | **1.299** [1.242, 1.389] | 125 / 128 | **1.370** [1.303, 1.422] | 126 / 128 |
| 3,465,600 | **2.653** [2.440, 3.014] | 128 / 128 | **2.837** [2.514, 3.003] | 128 / 128 |

The first tested size with a lower bound above one at that and every
larger size was **437,552 bytes for text** and **65,536 for curves**.
These are observations at four discrete points on one host. The two
samples contain different functions. Their difference does not show
that the choice of input language causes a different crossover.

### Where the time went

These are medians in milliseconds. The final column sums creation,
validation and one large execution within each measurement before
taking the median. Ratios of these aggregate medians can differ from
the paired task results above.

| Tasks | Path | Create | Through validation | 3,465,600-byte run | Total with large run |
|---|---|---:|---:|---:|---:|
| Text | Original scalar | 1.483 | 2.210 | 12.605 | 15.005 |
| Text | Scalar → vector | 1.642 | 2.218 | 3.091 | 5.418 |
| Text | From existing scalar | 1.489 | 2.495 | 3.127 | 5.737 |
| Text | GCC -O2 from vector C | 31.363 | 32.493 | 3.280 | 35.890 |
| Curve | Original scalar | 1.553 | 2.595 | 13.619 | 16.085 |
| Curve | Scalar → vector | 1.711 | 2.288 | 3.110 | 5.519 |
| Curve | From existing scalar | 1.488 | 2.470 | 3.124 | 5.759 |
| Curve | GCC -O2 from vector C | 31.407 | 32.468 | 3.272 | 35.772 |

The last two paths start with prepared inputs. GCC gets explicit
packed C arithmetic and a preassembled stream loop. The execution
times of both vector implementations are close. The large total time
difference against GCC is mostly in program creation. Starting from
an existing scalar file saved little time in this setup. Process
launch and Python's waiting behavior matter at this scale.

All 5,120 creations and 20,480 further uses passed on a single pinned
logical CPU of an Intel Xeon Platinum 8573C with memory-backed files,
GCC 14.2.0 and Python 3.12.14. No system guests were running. The
clock excludes training, source preparation, disk durability and
distribution. These intervals reflect the tasks sampled on this host.
The earlier [timing experiments](../lab/SPEED.md) used a larger
validation input. Avoid comparing their absolute totals to these.

[Timing plan](TIMING.md) · [Code](measure.py) · [All observations](observations.json.gz) · [Summary](speed.json)

## Reproduce

```sh
python3 -B machine.py
python3 -B -m unittest test_lanes
python3 -B measure.py verify
TMPDIR=/dev/shm python3 -B validate_lanes.py
```

The first check reproduces the writer and the fitted model byte for
byte. The timing replay uses the stored observations. The last command
reruns the entire correctness study and compares the resulting record
with the published one. It needs Python, NumPy, GCC and executable
temporary storage. Substitute a suitable directory if shared memory
is mounted with `noexec`. The demo itself only needs the two supplied
native executables and ordinary shell utilities.
