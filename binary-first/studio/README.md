# Proof Studio

Three self-contained pages let you try different ways to create a Linux
executable. Save the HTML file and open it in a recent browser. All
three pages work offline.

| Start with | Open | What it produces |
|---|---|---|
| A short text prompt | [Word Writer](Word-Writer.html) | A scalar or 16-pixel grayscale program and recovered C |
| A curve for one neural attempt | [Bit Writer](Bit-Writer.html) | A verified arithmetic program or a refusal |
| A drawing of any tone curve | [Proof Studio](Proof-Studio.html) | An exact program with a table fallback |

## Change one bit of a program

In [Word Writer](Word-Writer.html), the first prompt includes `add 37`.
Click the leftmost bit, labeled 128. The prompt now says `add 165`.
Only one bit in the entire 525-byte executable has changed. The
grayscale preview and recovered C update at the same time. Move the
divider to compare original and transformed pixels.

Select **16 pixels · SSE2** for a second writer. It works from the
complete scalar file. Switch that same bit again. The [vector program](../lanes/example-vector)
contains five copies of the number, one for leftovers at byte 517 and
four in the gold bytes beginning at 796. The program is now 826 bytes
long and computes the same image as its scalar counterpart. Try both
download options on a Linux x86-64 machine. The page lists the commands
to compare the files and check every output value.

![Word Writer showing four selected copies of the number 37 in a packed instruction](word-vector.png)

The browser reads the learned bit selectors directly from the embedded
[text writer](../words/proof-words) and [vector writer](../lanes/proof-lanes).
It never loads either file as native
code. Use **Download executable** to save the filter. Download its
**Input** and **Expected** outputs for a test with the 640 × 256 raw
chart. The [language guide](../words/README.md) describes the supported
phrases and four training numbers.

## Make a collection in the same page

Open **Create a batch of up to 256 programs**. Each line is a separate
request. **Add current prompt** copies the current editor text into the
list. **Download archive** saves all the vector programs together in
`filters.tar`. An invalid line withholds the archive and identifies the
line that needs attention. To reproduce the entire archive from the
same prompts on Linux, also save **Batch writer** and **Prompts**.
The [command-line example](../batch/README.md) checks the output of
all four included requests on a complete ramp of input values.

Expand **Check every program before running it** to download the
[native checker](../check/README.md) and one file containing all your
expected results. A separate arithmetic reader works directly from the
text. The page withholds the archive and curves on disagreement. On
Linux the checker examines a saved archive without executing its members.
This is separate from loading and testing them.

## Inspect a neural prediction

Save [Bit-Writer.html](Bit-Writer.html) and open it locally. The page
contains the [actual Linux writer](../lab/proof-brain) as data. Its
[JavaScript reader](readbrain.js) finds the matrices at their known file
offsets and reproduces the numerical inference. The first selection
predicts 20 arithmetic bytes for a 535-byte file. Move the bit slider
to examine earlier decisions, including padding. Choose **Studio** in
the curve menu for a failure. The prediction for that curve gets 36
levels right. There are 220 differences, even though the curves look
almost identical on screen.

The Linux writer, the requested curve and any accepted output can be
downloaded separately. The page gives commands for checking the result
on x86-64 Linux. The browser reads the embedded weights as data and
never executes native bytes.

## Draw a curve for an exact writer

Download [Proof-Studio.html](Proof-Studio.html) and open the saved file in a current
browser. GitHub displays the source when you click the file. Use **Download raw
file** to get the working page. The trained model, code, screenshot channel,
instruction set and executable layouts are all inside. It works offline.

Choose a preset or draw the output intensity for each input value. The left and
right arrows move the cursor. Up and down adjust a value. Hold Shift for steps
of eight. **Reset** restores the identity. **Show input** lets you check the
source pixels. The demonstration image uses the green channel of
[the desktop window](../hello-proof.png).

Choose the architecture of your Linux machine and download **Sample input**,
**Expected output** and **Download ELF**. The page prints commands for that
target. Use a fresh directory, a trusted copy and ordinary user privileges.
The tiny programs operate on headerless unsigned 8-bit samples. Feeding
them a compressed image would transform every byte, including the header.
The raw sample has 760 columns and 570 rows.

## Follow a drawn curve to its bytes

1. JavaScript evaluates the [frozen network](../lab/results/training.json)
   locally. Its first two output heads score the two halves of a prefix.
2. The [inverse solver](../lab/BACKWARD.md) pairs prefixes with suffixes.
   It performs a second search with the same constraints in short-code
   order so you can see the marginal benefit or cost of ranking.
3. For x86-64 the first exact solution becomes a variable-length region
   of arithmetic machine instructions. An unmatched request uses a fixed
   loop and a read-only table. ARM64 and RISC-V 64 use the table for all
   curves. There is no C compiler, assembler or linker on this path.
4. The reader decodes the resulting file, regenerates it, checks every
   byte, and compares the recovered behavior with all 256 input-output
   pairs. Expand **Read the C function** for the recovered function.
   You can save that function without compiling it.

The preview uses the requested values. The host browser never loads the ELF
as executable code. The 256 checks concern the decoded pixel function. Use
the downloaded test pair to exercise the whole program. The short-code
comparison counts candidate functions, excluding index construction and
model inference. The opening preset was selected for a large difference
in that count. See the [whole population](../lab/results/backward.json)
for a fairer comparison.

## Verify or rebuild

Run from this directory with Python 3.11 or later. Verification reads the
existing lab artifacts. The builder refuses to overwrite files.

```sh
python3 -B build.py --verify
python3 -B bitpage.py --verify
python3 -B wordpage.py --verify
python3 -B build.py --out /tmp/my-studio.html
python3 -B check.py
python3 -B check_bits.py
python3 -B check_words.py
python3 -B check_batch.py
OPENBLAS_NUM_THREADS=1 python3 -B check.py --full --ports
OPENBLAS_NUM_THREADS=1 python3 -B check_bits.py --full
OPENBLAS_NUM_THREADS=1 python3 -B check_words.py --full
OPENBLAS_NUM_THREADS=1 python3 -B check_batch.py --full
```

The browser test uses Playwright for Python and an installed Chromium on
Linux x86-64. It denies network access, operates the visible controls,
checks downloads against the independent Python implementation, runs
the recognized x86-64 files, and checks layouts down to 320 pixels.
`--ports` adds QEMU user-mode execution of two foreign downloads.
`--full` uses NumPy to compare every scalar ELF and both search counts
against Python on the entire 15,210-function holdout. The Bit Writer
check compares the browser with the freestanding native process for
all 21 presets. Its `--full` mode checks every decision and accepted ELF
on the same holdout. The Word Writer replay compares all 6,143 scalar
and 6,143 vector browser files with the native processes and checks
every response and C function. The vector files must reproduce the
published [ordered digest](../lanes/evidence.json).
It also requires all 289 negative cases to be refused. The batch replay
compares 56 entire archives with all 14,335 programs against the single
native process and checks both recorded digests. These tests need an
executable temporary directory and a browser with BigInt and DecompressionStream.
