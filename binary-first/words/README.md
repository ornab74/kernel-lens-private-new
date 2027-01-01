# Type a short request. Receive a Linux executable.

**[Try the offline prompt editor](../studio/Word-Writer.html)** ·
[Browser guide](../studio/README.md) · [Twenty methods](../INNOVATIONS.md)

On Linux x86-64, this request creates a **525-byte executable**.

```sh
work=$(mktemp -d)
printf 'halve the brightness then add 37 then invert\n' |
  ./proof-words > "$work/filter" &&
  cmp "$work/filter" example-filter &&
  chmod 700 "$work/filter"
"$work/filter" < ../lab/example/ramp.u8 > "$work/result"
cmp "$work/result" expected.u8
```

Use a trusted checkout. Start in `binary-first/words`. For an
automated walkthrough, run **`sh demo.sh`**. It checks the files,
creates the program and tests all 256 byte values. If a ZIP extractor
drops permissions, run `chmod +x proof-words` first. The writer is a
7,296-byte static Linux program. Both processes run without a compiler,
assembler, linker, Python, network connection or dynamic library.

For a second step, feed the resulting binary into the [16-pixel
writer](../lanes/README.md). In the offline editor, choose **16 pixels
· SSE2** to see the learned transformation and save either version.

The generated program reads raw grayscale bytes and writes one byte for
each input byte. For the example, the value 100 becomes 50, then 87,
then 168. A PNG or JPEG needs a separate decoder.

| Input | Program | Output |
|---|---|---|
| [Text prompt](example.txt) | [proof-words](proof-words) | [Generated executable](example-filter) |
| [Gray ramp](../lab/example/ramp.u8) | [Generated executable](example-filter) | [Expected bytes](expected.u8) |
| [Generated executable](example-filter) | [Optional reader](readback.py) | [C after generation](pixel.c) |

## Try a new request

```sh
printf 'darken the image by 23 then double every pixel\n' |
  ./proof-words > "$work/second" &&
  python3 -B readback.py "$work/second" --source "$work/second.c"
```

The optional reader uses Python 3.11 or later. It identifies all
instructions and verifies the complete file without running it.
Read the normalized command line or the recovered C to check the
interpretation. Every word that selects a command is listed below.

| Command words | Effect |
|---|---|
| `add`, `raise`, `increase`, `brighten` | Add a decimal number, saturating at 255 |
| `subtract`, `lower`, `decrease`, `darken` | Subtract a decimal number, saturating at 0 |
| `invert`, `negative`, `complement` | Replace the value with 255 minus the value |
| `double`, `twice` | Double and saturate at 255 |
| `halve`, `half` | Divide by 2, rounding down |

Use one to four clauses separated by `then`. The first two rows require
one number from 1 to 255 without leading zeros. Other rows take none.
Case is ignored. The limit is 511 bytes. Use ASCII letters, digits,
space, tab, CR and LF. Punctuation and unknown words produce a refusal.
The 17 context words in [model.json](model.json) contribute no
instructions. Order within a clause is ignored. A syntactically valid
phrase may still be a poor description of what you wanted. For example,
`half then double` and `double then half` are different programs.

Supply one prompt followed by EOF. A valid request returns 0. A refusal
returns 2 with zero output. A read or write failure normally returns 1.
Check status before using a file. A signal or write failure can leave
partial output. Use fresh paths since shell redirection can replace a file
before a program starts.

## How four numbers teach a bit field

The [training set](examples.txt) contains 44 phrases paired with literal
x86-64 instruction bytes written by an LLM. For each word, the learner
asks whether every output bit can be explained consistently. The ten
possibilities are a zero, a one, or a copy of any one of the eight input
bits of the decimal operand. The output slots include the opcode,
operand, saturation instructions and zero padding. No argument position
is supplied to [the learner](fit.py).

Read the training inputs as a small matrix. The rightmost column
below is the least significant input bit.

| Decimal | Bit 7 | Bit 6 | Bit 5 | Bit 4 | Bit 3 | Bit 2 | Bit 1 | Bit 0 |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 85  | 0 | 1 | 0 | 1 | 0 | 1 | 0 | 1 |
| 102 | 0 | 1 | 1 | 0 | 0 | 1 | 1 | 0 |
| 120 | 0 | 1 | 1 | 1 | 1 | 0 | 0 | 0 |
| 128 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Column ID | 8 | 7 | 6 | 5 | 4 | 3 | 2 | 1 |

Read each column from top to bottom with weights 1, 2, 4, 8.
All eight signatures differ. Constant zero and one have IDs 0 and 15.
Three training numbers could distinguish at most eight possibilities.
Four therefore suffice and are minimal for one unrestricted choice among
these ten hypotheses. This small proof depends on the choice of model.
It gives no guarantee for operations that carry across bits or combine
multiple inputs in a single encoded bit.

The model learns that the second byte in `add` copies the eight operand
bits in order. In the prompt above, 37 becomes `25` in hexadecimal.
The ten emitted bytes at file offset 514 are

```text
d0 e8                 halve
04 25 19 d2 08 d0     add 37 with saturation
f6 d0                 invert
```

The [native predictor](emit.py) contains 612 bytes of hand-encoded
instructions. It reads the prompt, selects a learned row, predicts
64 bits per clause and writes the resulting arithmetic in a fixed
Linux stream loop. Its permitted instructions, vocabulary and constant
file layout were designed in advance. The numerical learner is a small
symbolic model. The larger language model authored the training labels
and native generator. It does not run on the target machine.

## Test results

[Plan](PLAN.md) · [Frozen model](model.json) · [Results](evidence.json) ·
[Validation code](validate_words.py) · [Timing design](TIMING.md) · [Speed report](../lab/SPEED.md)

- The 2,047 one-clause prompts covered 513 functions. All 502 numeric
  instructions absent from training were correct. We tried the value
  37 during development. Removing both operations for 37 leaves
  **500 of 500** instructions for untouched operands.
- Copying the whole instruction for the closest training number got
  **0 of 502** right. The independent handwritten rule also got 502 of
  502 right. Learning the field saves the work of specifying the
  operand location under these assumptions. The rule is a strong option
  when that location is already known.
- All 4,096 two-to-four-clause compositions worked. Each defines a
  distinct nonconstant function outside the earlier 85,258-function
  [catalogue](../lab/PLAN.md). This measures new combinations of known
  operations. All words were known.
- In total 6,143 generated processes produced **51,865,349 checked
  bytes**. All 289 invalid test prompts were refused without output.
  The recovered C for 48 cases also ran correctly under GCC.

On a separate [timed run](speed.json) of 128 four-step cases from
this cohort, prompt processing and creation took a median 1.50 ms.
Through validation the median was 4.70 ms, compared with 6.50 ms
for TinyCC with the C already prepared. The paired interval for
TinyCC elapsed time divided by direct elapsed time was 1.33 to 1.41.
This measures one CPU and a small, controlled language.

## Reproduce

```sh
sha256sum -c SHA256SUMS
python3 -B emit.py
python3 -B -m unittest test_words
python3 -B validate_words.py
```

Rebuilding the writer uses the [shared Linux header](../lab/brain.py)
and NumPy. The tests need Linux x86-64, executable scratch space and GCC
for the optional independent C path in the full validation. These
dependencies are confined to reproduction. Neither `proof-words` nor
its output invokes them. The separate [curve writer](../lab/BRAIN.md)
learns from brightness functions with a neural network and can decline
predictions. Its evidence and accuracy apply to a different task.
