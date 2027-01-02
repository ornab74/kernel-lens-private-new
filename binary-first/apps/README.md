# Proof apps

**[Download the offline studio](Studio.html)** · **[Results and limitations](RESULTS.md)** · **[Reproduce the experiments](REPRODUCE.md)** · **[Read the original plan](PLAN.md)**

Type `column 2 | at least 256 | plus 63 | divide 64 | times 64 | annotate`.
A 13,328-byte native predictor reads the prompt and writes a new Linux
executable. The program reads tab-separated rows, skips rows smaller than
256 in the chosen column and prefixes the remaining rows with that value
rounded up to a multiple of 64, using unsigned 32-bit arithmetic.
It works on a real Linux symbol table. There is no compiler, assembler,
linker, source file, model service or interpreter in that generation path.

The five applications cover table processing, search, signed integer
sorting, HTTP access reports and P6-to-PNG conversion. A sixth output is a
classic BPF data filter that the Linux kernel can run on a private socket.
The CPU applications target **Linux x86-64**, 4 KiB pages and SSE2.

**[Inside the Linux guest](boot/README.md)**. In a separate
integration check, each guest starts with just the two writers and
a static test supervisor. The writers generate and run the requested
applications inside the guest. The supervisor checks each file against
a predeclared digest. See [the initial filesystem](boot/schedule.json).

**Scope of the learning.** The models are small supervised regressions
fit to human-designed encodings. The application runtimes, vocabulary,
semantics and training labels are supplied. The predictor learns how
choices and numeric inputs change bytes. The table writer can compose
up to 128 variable-length operations from one-operation training examples.
It cannot implement arbitrary requests or discover a new algorithm. The
reader recovers equivalent, standalone C within these known families.
It cannot reconstruct arbitrary executables or recover lost author names,
comments and source history.

## Three ways to try it

### Use the offline studio

Download [Studio.html](Studio.html) with **Download raw file** on GitHub.
Open it locally in a modern browser with Web Crypto. It contains the
fitted coefficients and an independent JavaScript implementation of
prediction and readback. Choose a tool, edit the request and inspect
**Bytes** or **Source**. **Open saved file** recognizes files from this
studio, including the 80-byte policy. The page checks inputs locally
and makes no online inference calls. It never executes a downloaded ELF.

A repository preview that disables scripts, local files or Web Crypto
may require downloading the HTML and opening it in a regular browser.
The command line below supports all three generations of files.

### Use only Linux and a shell

Run the following from `binary-first/apps` in a trusted checkout.
The demo checks the original examples, produces the binaries again
and compares the program outputs. No elevated privileges are required.

```sh
sh demo.sh
```

To make a **new** application, run the revised numerical writer directly.
This example checks that it exactly reproduced the saved sample before
making it executable. Use a shell with an executable temporary directory.

```sh
set -eu
work=$(mktemp -d)
printf '%s\n' 'column 2 | at least 64 | plus 63 | divide 64 | annotate' \
  | ./table/proof-table > "$work/report"
cmp "$work/report" table/annotate/app
chmod 700 "$work/report"
"$work/report" < examples/pipe/input.tsv
```

Output, with tab separators, is

```text
4	wide	256
3	near	129
1	buffer	64
129	end	8193
```

The writers read one complete request on standard input and stop at EOF.
The first writer handles the four fixed tools and the socket policy.
The second handles table queries.

| Requested program | Revised writer | Output |
|---|---|---|
| `count matching lines ignoring case in 64k blocks: error` | `./wide/proof-apps` | Linux ELF |
| `sort integers ascending, unique, plain, reject blanks in 4k blocks` | `./wide/proof-apps` | Linux ELF |
| `summarize http by status as csv with ranges, strict in 64k blocks` | `./wide/proof-apps` | Linux ELF |
| `encode ppm as gray png, original, mirror, top down in 64k blocks` | `./wide/proof-apps` | Linux ELF |
| `column 2 \| at least 1024 \| count` | `./table/proof-table` | Linux ELF |
| `column 2 \| plus 0 \| stats` | `./table/proof-table` | Linux ELF |
| `column 2 \| divide 64 \| histogram` | `./table/proof-table` | Linux ELF |
| `accept telemetry version 1, 256 bytes, level 5 or higher, devices 1 to 16, events 1 to 32` | `./wide/proof-apps` | Linux classic BPF |

A generated worker is 4,608 bytes on disk. Its zero-filled working memory
can be much larger. The socket filter is data for the kernel, with no ELF
header or process entry point. Never run a policy as a CPU program.

### Check a new prompt and recover C

[app.py](app.py) is an optional Python standard-library wrapper. It checks
the writer digest, asks the native writer for bytes, decodes the result
and compares the recovered request with the input before it saves the file.
It refuses to overwrite a destination. Use only the first command to write
a binary. Recovery and compilation are separate operations.

```sh
set -eu
work=$(mktemp -d)
python3 -B app.py write \
  'column 2 | at least 256 | plus 63 | divide 64 | times 64 | annotate' \
  "$work/symbols"

gzip -dc wide/inputs/symbols.gz > "$work/arm64.tsv"
"$work/symbols" < "$work/arm64.tsv" > "$work/report.tsv"
head -n 5 "$work/report.tsv"
python3 -B app.py read "$work/symbols"
python3 -B app.py recover "$work/symbols" "$work/symbols.c"
```

The next commands are **optional verification**. They start from the C
file recovered in the previous step. They do not participate in prediction.

```sh
gcc -std=c11 -O2 "$work/symbols.c" -o "$work/from-c"
"$work/from-c" < "$work/arm64.tsv" > "$work/rebuilt.tsv"
cmp "$work/report.tsv" "$work/rebuilt.tsv"
```

Use `app.py write --original` to generate the first release. Use
`app.py write --second` for the earlier table runtime. `app.py read`
and `app.py recover` automatically recognize all releases. Unrecognized
code, inconsistent operands or unexpected padding cause rejection.
The C implementations may use equivalent algorithms. For example,
the revised sorter skips constant digits and its reference C makes all
eight passes.

## What you can ask for

Punctuation, spaces, case and order are significant. A single final LF
or CRLF is accepted by the one-request writers. The [choice table](language.py)
and [TSV training vocabulary](chain.py) define the full grammar.

**Table queries** start with `column N`, contain one through 128 operations
and finish with one output word. Use exactly ` | ` between steps. Columns
are one-based, from 1 to 65,535. Operations have a decimal operand with
no leading zeroes except the number zero itself.

| Operation | Behavior |
|---|---|
| `plus N`, `minus N`, `times N` | Arithmetic modulo 2³² |
| `divide N`, `mod N` | Unsigned integer quotient or remainder, positive N |
| `mask N`, `or N`, `xor N` | Bitwise AND, OR, XOR |
| `floor N`, `cap N` | Raise to a minimum or lower to a maximum |
| `equals N`, `exclude N` | Keep equal or unequal values |
| `at least N`, `at most N`, `above N`, `below N` | Inclusive or strict selection on the current value |
| `values`, `annotate` | Print each surviving value alone or before the input row |
| `count`, `sum` | Print one checked unsigned 64-bit total |
| `stats` | Print count, sum, minimum and maximum separated by tabs |
| `histogram` | Print each nonempty bin and its count, ordered by result value |

The selected column must be a nonempty unsigned 32-bit decimal field.
Other columns are bytes. A terminal carriage return is stripped.
The last record can lack a newline. Filtering is ordered. Once a row
fails a condition, subsequent operations for that row are skipped.
For example, `column 1 | plus 1 | below 10 | sum` transforms before testing.

The last two modes use the [third table writer](table/README.md).
For an empty input or selection, `stats` prints zero count and sum
followed by two dashes. Histogram keys must lie between 0 and 65,535
after all transformations. A larger surviving key or a counter
overflow returns status 2. The histogram uses an array of 65,536
unsigned 64-bit counters and writes only after the input is complete.

Try a summary over the Linux symbol index. The output columns are
`395561`, `100662124`, `2` and `31975`. Some symbols share code,
so the sum of lengths does not measure the kernel's file size.

```sh
set -eu
work=$(mktemp -d)
python3 -B app.py write 'column 2 | plus 0 | stats' "$work/lengths"
gzip -dc table/symbols.tsv.gz > "$work/large.tsv"
"$work/lengths" < "$work/large.tsv"
python3 -B app.py recover "$work/lengths" "$work/lengths.c"
```

**Search** uses `print` or `count`, then `matching` or `nonmatching`,
`lines` or `nul records`, and `case sensitive` or `ignoring case`. Add a
block-size suffix, a colon, one space and a literal of 1–63 printable
ASCII bytes. Folding is ASCII-only. Printing adds the selected delimiter
to a final unterminated match.

**Sort** starts with `sort integers ascending` or `sort integers descending`.
Choose `keep repeats` or `unique`, `plain` or `numbered`, and `reject blanks`
or `skip blanks`. Separate these choices with a comma and space. Follow
with the block-size suffix. It handles signed 64-bit decimal input with
an optional sign, including the most negative integer, and at most
2,097,152 values.

**HTTP** starts with `summarize http by status` or `summarize http by class`.
Choose `as tsv` or `as csv`, then `with totals` or `with ranges`, then
`, strict` or `, skip malformed` and the block-size suffix. The extractor
uses the first quoted request, allowing backslash escapes, followed by
a status in 100–599 and a 32-bit unsigned byte count or a dash. The
dash counts as zero. The output fields are group, count, total and,
when requested, minimum and maximum. It handles this log projection,
with no claim to parse every server's log dialect.

**PNG** starts with `encode ppm as gray png` or `encode ppm as color png`.
Choose `original` or `inverted`, `straight` or `mirror`, and `top down` or
`bottom up`, with a comma and space before each choice. Add the block-size
suffix. Input is one binary P6 image with maxval 255, one whitespace
byte before the raster, dimensions up to 8192 and total size at most
64 MiB. Pixel bytes are checked exactly. Stored DEFLATE blocks make
the output lossless but generally larger than compressed PNG files.

For the four fixed tools the block-size suffix is ` in 4k blocks` or
` in 64k blocks`. The TSV processor always uses 64 KiB blocks. The
record limit is 1 MiB for the row-oriented programs.

## Generate many programs

The [current batch writer](bulk/README.md) accepts 1–256 TSV queries
and up to 1 MiB of prompt data. Put one request on each line and end
every line with LF. The writer installs a seccomp filter before reading
input, supports all six outputs and writes consecutive 4,608-byte ELF
files. It rejects an entire malformed batch before writing any of them.
Discard the stream after any I/O error.

```sh
set -eu
work=$(mktemp -d)
./bulk/proof-batch < many/prompts.txt > "$work/images.bin"
python3 -B -m bulk.write many/prompts.txt "$work/programs" --sources
cat "$work/programs/manifest.json"
gzip -dc wide/inputs/symbols.gz | "$work/programs/app-002"
```

The wrapper checks every individual image before creating the destination.
A complete export has a final `manifest.json`. A storage failure can
leave an incomplete directory, so check the exit status.

These commands show two alternative ways of making the same programs.
The second also recovers C. The original four-output batch writers
[proof-many](many/proof-many) and [proof-dense](many/proof-dense)
remain available through [batch_apps.py](batch_apps.py) to reproduce
the first [batch study](RESULTS.md#batch-experiment).

## Run a policy in the Linux kernel

Each worker first sets `no_new_privs` and installs a seccomp filter
that permits only reading descriptor 0, writing descriptor 1 and exiting
on the expected architecture. The process stops if policy installation
fails. Streams must be provided by the caller. There is no control over
the trustworthiness of an inherited file descriptor. The new
`bulk/proof-batch` writer applies the same restrictions to itself.
They do not extend to the other writers, Python tools, caller or
measurement harness.

The other kernel target is a local socket admission filter. Its five
choices are schema version, exact length, minimum level, device bound
and event bound. See [the exact schema and proof](RESULTS.md#linux-admission).
The command below attaches and locks the policy on one unnamed Unix
datagram socket pair, sends the local records, checks the kernel's
decision on each one and passes accepted log lines to the generated
HTTP program. The socket disappears when the process exits.

```sh
set -eu
work=$(mktemp -d)
python3 -B app.py write "$(cat examples/gate/prompt.txt)" "$work/errors.cbpf"
python3 -B app.py write "$(cat examples/http/prompt.txt)" "$work/report"
gzip -dc inputs/http.gz > "$work/access.log"
python3 -B telemetry.py "$work/errors.cbpf" --local-http \
  < "$work/access.log" > "$work/errors.log"
"$work/report" < "$work/errors.log"
```

The expected three rows are

```text
403,1639,18029,11,11
404,2457,29484,12,12
503,1638,19656,12,12
```

`--local-http` is specific to the eight-route local benchmark. Without
it, [telemetry.py](telemetry.py) accepts a stream of unsigned big-endian
16-bit lengths and exact frame bytes, as in [frames.bin](examples/gate/frames.bin).
The Python demonstration includes extra checks. The published kernel
timings use a separate C harness with the identical filter bytes.

## Operating boundaries

* Run as an ordinary user on Linux x86-64 with seccomp filter support.
  Some containers disable further filters or execution on temporary
  storage. Use a compatible disposable Linux environment for testing.
* Worker exit codes are 0 for success, 1 for I/O failure, 2 for invalid
  input and 3 for unavailable confinement. A closed pipe can also
  terminate a process with SIGPIPE. Streaming workers can emit complete
  blocks before discovering a later error. Check status before using output.
* Resource limits and authentication remain the caller's responsibility.
  A schema-valid packet may still contain untrusted data. Checking a
  digest against the same checkout establishes consistency only. Start
  with a trusted revision.
* All guest experiments use stock Linux images, no external networking
  and disposable memory-backed storage. No host-wide filter, kernel
  replacement, CVE fix or fleet-wide performance claim is part of this lab.

The initial measurement included 80 primary prompts. **0.432 ms** was
the median creation cost. In a separate comparison the second release
completed a six-workload bundle **1.55× as fast** as the originals.
The current table writer beat its predecessor on 24 of 25 comparable
jobs. Its ratio of summed times relative to GCC was **1.026×** across
31 table jobs, including six new reductions.
The compact kernel policy saved **16.15% of host elapsed time** on a
local error-routing replay and added **15.21%** with all-valid traffic.
See [the denominators, uncertainty and losses](RESULTS.md) before using
these numbers. The [replay guide](REPRODUCE.md) includes a small Git
checkout, a full rebuild and an independent QEMU rerun.
