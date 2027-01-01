# From an output curve to a running Linux program

This lab contains a neural network that predicts machine instructions
bit by bit, an exact alternative and a reader that recovers editable C.
All three operate on a deliberately small problem. A program transforms
each raw grayscale byte independently. You provide the desired output
for each of the 256 possible input values.

[Twenty methods and the science](../INNOVATIONS.md) · [Inspect the bits offline](../studio/Bit-Writer.html) · [Draw and export in a browser](../studio/README.md) ·
[The custom window](../README.md) · [Example prediction](example/README.md) · [Start from a sentence](../words/README.md)
· [Creation and execution times](SPEED.md)

## Try it with no compiler, Python or network

Use a trusted checkout on **Linux x86-64**. Start in this directory with
a fresh scratch folder. The executables below are ordinary static ELF
programs. None requires elevated privileges or installation.

For the entire example, run **`sh demo.sh`**. It checks the published
files, runs all three native writers and leaves their results and pixel
tests in a new folder. If the checkout lost its executable flags, restore
them with `chmod +x hello-proof-native proof-brain proof-join proof-factory`.
To follow each step individually, continue below.

```sh
work=$(mktemp -d)
./hello-proof-native
./proof-brain < example/response.u8 > "$work/filter" &&
  cmp "$work/filter" example/predicted &&
  chmod +x "$work/filter"
```

`hello-proof-native` prints `hello proof`. The second command starts the
neural generator and creates a separate 535-byte program. `cmp` should
be silent. Compare the same transformation from three different writers.

```sh
./proof-join < example/response.u8 > "$work/exact" &&
  chmod +x "$work/exact"
./proof-factory < example/response.u8 > "$work/table" &&
  chmod +x "$work/table"
"$work/filter" < example/response.u8 > "$work/learned.out"
"$work/exact" < example/response.u8 > "$work/exact.out"
"$work/table" < example/response.u8 > "$work/table.out"
cmp "$work/learned.out" "$work/exact.out"
cmp "$work/learned.out" "$work/table.out"
```

The last example deliberately treats the specification as sample data
and compares the outputs of three different files. Use `example/ramp.u8`
for an independent check against the requested specification itself.

```sh
"$work/filter" < example/ramp.u8 > "$work/check.u8"
cmp "$work/check.u8" example/response.u8
```

The generated programs read and write uncompressed bytes. They do not
parse PNG or JPEG files. The [Studio](../studio/README.md) provides
a 760 × 570 raw sample, a preview and expected output.

| Program | One request | Output |
|---|---|---|
| [proof-brain](proof-brain) | Exactly 256 bytes, then EOF | A verified scalar ELF on a match. Status 2 and zero output on a model miss. |
| [proof-join](proof-join) | Exactly 256 bytes, then EOF | An arithmetic ELF when reachable in four steps. A table ELF otherwise. |
| [proof-factory](proof-factory) | Any whole number of 256-byte records | One fixed-layout, 4,352-byte table ELF per record, concatenated. Split before use. |

The writers return 1 for input-length or I/O errors. A truncated final
factory record can follow already emitted complete records. A shell's
output redirection can create an empty file before a program starts.
Check the exit status before treating an output as executable.

## Try a specific arithmetic body and recover source

These helpers use Python 3.11 or later. Plain emission and readback work
without NumPy. The trained Python models use NumPy. We used Python 3.12
and NumPy 2.3.5 for the experiments.

```sh
python3 -B direct.py threshold-80 --curve "$work/desired" --output "$work/reference"
python3 -B proof.py --curve "$work/desired" --proposal 043019d208d0248000c019d208d0 --backend scalar --output "$work/candidate"
cmp "$work/candidate" "$work/reference"
python3 -B proof.py --inspect "$work/candidate" --source "$work/pixel.c"
cat "$work/pixel.c"
```

The CLI checks the supplied bytes against the closed vocabulary and all
256 desired outputs. It rejects a partial or incorrect proposal. A source
expression never chooses the instructions in this path.

```sh
python3 -B proof.py --list
python3 -B proof.py --ops half plus64 --output "$work/soft"
python3 -B proof.py --ops invert --output "$work/invert"
python3 -B proof.py --fuse "$work/soft" "$work/invert" --output "$work/both"
python3 -B portable.py "$work/both" aarch64 "$work/arm"
python3 -B portable.py "$work/arm" riscv64 "$work/riscv"
```

`--ops` emits the sixteen-lane SSE2 version unless you choose
`--backend scalar`. `--curve` uses the learned order with exact backward
search unless you ask for `--mode exact` or `--mode lookup`. The portable
forms move the verified **behavior** to a fixed read-only table.
Source lifting is specific to recognized files. It recovers a scalar
function, even when the input uses vector instructions.

## Read the results in order

The experiments preserve incorrect guesses and the order in which we
learned from them. Execution counts across experiments overlap. A test
of another implementation on the same responses is a replication of
behavior, not a fresh generalization sample.

| Question | Protocol | Result |
|---|---|---|
| Can four independent heads predict instructions? | [Population](PLAN.md) | [630 first choices and 9,777 top-64 matches out of 15,210](results/accuracy.json) |
| Can earlier choices guide exact synthesis? | [Backward search](BACKWARD.md) | [7.46 vs 319.76 candidates on average](results/backward.json) |
| Do emitted files actually run? | [Native validation](validate.py) | [45,630 generated images, plus 2,016 boundary runs](results/native.json) |
| Do other ISAs preserve the result? | [Retargeting](portable.py) | [30,420 ARM64 and RISC-V emulated runs](results/portability.json) |
| Can four-position weights help at depth five? | [New functions](DEPTH.md) | [4,096 exact solutions, 11.20 vs 113.71 checks](results/depth.json) |
| Can independent bit predictions replace fragments? | [Bit prediction](BITS.md) | [Failed the first six-step comparison, 96 vs 842](results/bit-score.json) |
| Do earlier generated bits help? | [Conditional test](CAUSAL.md) | [1,379 vs 83 on a new 4,096-case six-step cohort](results/causal-score.json) |
| Can the neural generator run without Python? | [Neural ELF](BRAIN.md) | [6,129 accepted, 9,081 declined, zero differences from Python](results/brain.json) |
| Can a small native index handle misses? | [Five-probe join](JOIN.md) | [85,258 arithmetic and 4,352 table files, all run and checked](results/join.json) |
| How long does it take? | [In-process and CLI paths](TIMING.md) | [Resident vector generation and validation took 1.56 ms at the median](results/speed.json) |
| What does a neural refusal cost? | [Standalone writers](WRITERS.md) | [All 21 fallbacks included, 4.25× paired ratio against GCC -O2](results/writers.json) |
| Does the advantage survive a fast compiler? | [TinyCC](TINY.md) | [Neural then exact beats TinyCC on 84 of 128 tasks, exact alone on all 128](results/tiny.json) |
| Can the writer include prompt processing? | [Text timing](../words/TIMING.md) | [4.70 ms through validation versus 6.50 ms for TinyCC](../words/speed.json) |

The two six-step tests used **different samples**. Each credits one
predicted three-operation prefix followed by an exact suffix search.
The 6,129 four-step neural successes involve no suffix search. A second
attempt, an exact search or a table fallback cannot count as a successful
first guess.

## Reproduce the work

Use an executable temporary directory. Set both math thread limits
before importing NumPy. The frozen weights and numerical traces are
in [results](results). No retraining is required.

Run `python3 -B verify.py` for the combined quick check. Add `--history`
in a full Git checkout to verify the sequence of published plans, models
and results. This includes the append-only population extension in
[JOIN.md](JOIN.md) before collecting the expanded sample. Use `--full`
for all x86-64 process replays, `--ports` to include the two QEMU
emulators and `--browser` for the [browser tests](../studio/README.md).
Combining `--full` with `--browser` also checks both browser implementations
across the full held-out population. The individual commands follow.

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python3 -B -m unittest test_lab test_writers -v
python3 -B direct.py check
python3 -B brain.py --verify
python3 -B join.py --verify
python3 -B learn.py verify
python3 -B bits.py check
python3 -B causal.py check
```

For full replays, use the following commands. The native checks create
many short-lived processes. The raster fixture check in `validate.py`
uses ImageMagick `convert` to read the existing screenshot. The optional
C oracle regression uses GCC. The foreign replay compares emulator hashes
and version strings with the recorded Debian QEMU user-mode 10.0.13
tools as well as comparing generated outputs.

```sh
python3 -B reason.py --verify
python3 -B validate.py --verify
python3 -B depth.py --verify
python3 -B bitstudy.py --verify
python3 -B causal_study.py --verify
python3 -B validate_brain.py --verify
python3 -B validate_join.py --verify
python3 -B validate_ports.py --verify
```

Train the networks again with `python3 -B learn.py train --folder "$work/first"`,
`python3 -B bits.py train --folder "$work/bits"` and
`python3 -B causal.py train --folder "$work/causal"`. The last command uses
the published frozen bit encoder. Training durations and floating-point
reductions can vary across machines. The tools preserve published files
and require fresh training destinations. The weight files are little-endian
float32 arrays with shapes in the corresponding Python modules.

## Boundary of the result

An LLM authored the literal bytes, file layouts, native inference engine
and learning algorithms. Three small numerical models were trained
locally. Their targets and training populations are explicit. Their
results cannot establish performance for an LLM generating arbitrary
Linux programs. The kernel studies used separate conventional builds.
