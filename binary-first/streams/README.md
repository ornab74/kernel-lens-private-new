# A learned binary that remembers the previous byte

The pixel experiments apply one operation per byte. Serial transcripts
pose a different problem. Reading a line feed after a carriage return
should produce a different result from reading the same byte after a
letter. A fixed byte-to-byte lookup cannot do this.

The first learned attempt changed every carriage return into a line
feed. The shortest example that disproved it was a two-byte string.

| Input | First answer | Required answer |
|---|---|---|
| `0d 0a` | `0a 0a` | `0a` |

The learner added a second state. The [634-byte Linux file](examples/lines)
holds that state across buffer boundaries and writes the requested output.
The [recovered C](examples/lines.c) shows the distinction explicitly.

## Run it

Use a trusted checkout on x86-64 Linux. From this directory, the first
command should print the bytes `41 0a 42 0a 43 0a`. The next two learn
a program from examples and compare it with the published file. Use
new output filenames.

```sh
printf 'A\r\nB\rC\n' | ./examples/lines | od -An -tx1
python3 -B writer.py --learn lines --output new-lines
cmp new-lines examples/lines
python3 -B writer.py --inspect new-lines --source new-lines.c
cmp new-lines.c examples/lines.c
```

No external compiler, assembler, linker or package is required to create
these files. The writer runs in Python. The emitted programs need only
Linux. Their executable instructions change with the learned state
transitions. All three accept arbitrary raw bytes on standard input.

| Program | Behavior | Learned states | Example queries | Counterexamples | File size |
|---|---|---:|---:|---:|---:|
| [lines](examples/lines) | CRLF or lone CR becomes a single LF | 2 | 1,024 | 1 | 634 B |
| [spaces](examples/spaces) | A run of tabs and spaces becomes one space | 2 | 1,024 | 1 | 656 B |
| [paragraphs](examples/paragraphs) | Normalize newlines and limit runs of LF to two | 4 | 3,067 | 2 | 800 B |

## What the learner was allowed to ask

This experiment uses **active automata learning**. An example teacher
returns the desired output of an entire input. A second teacher holds an
independently specified finite state machine and can answer whether two
machines agree, or supply a shortest distinguishing input.

The [learner](machines.py) starts with one state. For a prefix `p` and
test suffix `s` it asks for the output of `p` and `ps`. It subtracts
the first output from the front of the second. Two prefixes that
give different remaining strings on any known suffix must be assigned
different states. The first shortest access string represents each
state. After a failed equivalence check, the learner adds suffixes
of the counterexample to its tests and closes the state table again.

The two teachers are meaningful supervision. An example log cannot
prove the intended behavior of unseen inputs. This study also
assumes that an output prefix is irrevocable and each input adds at
most one byte. It supports at most eight states and limits the encoded
instructions to one page.

## What is verified

The [writer](writer.py) groups transitions into contiguous comparisons,
then encodes state selection, copy, drop and constant output directly.
The reader checks branch destinations, reconstructs the transition
system, regenerates the file and checks every byte. It recovers only
this format. The resulting source describes `step`, the state transition,
with a return value of −1 for a dropped byte.

The checker explores pairs of states reachable in the decoded machine
and the independent reference. For each pair it tries all 256 next
bytes, compares immediate emissions and enqueues new successor pairs.
If this terminates without a mismatch, induction on input length gives
equal output for every finite string under those transition semantics.
There were 512, 512 and 1,280 checked product edges. The four-state
paragraph machine corresponds to five reachable reference states.

Machine encodings and operating-system I/O receive separate process
tests. [The certificate](certificate.json) records 5,286 native runs
and 5,286 runs of independently compiled recovered C, with boundary
and long-run inputs. A separate pipe test forces an input split by
waiting for output before sending the next piece.

## A real incident replay

An earlier [QEMU diagnostic](../../hyperscale/measurement/RECONCILIATION.md)
compared two ways of counting instructions. The counters agreed but
the combined check failed on all 16 attempts because a parser retained
a carriage return. We knew about this failure before writing the new
learner. The 16 logs are an integration check.

The native reader transformed 71,436 bytes into 70,568 bytes, exactly
matching Python's universal-newline reader across 868 CRLF pairs.
The existing validator then recovered **228 of 228 expected contract
values**. [Per-file digests](results/markers.json) identify the original
logs and transformed bytes. All 16 registered failures remain failures.
This experiment reran the parser and added zero kernel boots.

## A transfer check on Linux 6.12.100

The [plan](PLAN.md) reserved a second set of serial logs until the
[workload study was scored](https://github.com/ornab74/kernel-lens-private-new/commit/b631043).
The writer, reader and first certificate had already been published.
We then ran the unchanged 634-byte program on all 192 accepted logs
from that study. Some guests had already run when we planned the
transfer check. Those logs remained unopened by this experiment until
scoring of the workload study was complete.

The program normalized 16,344 CRLF pairs in 745,919 input bytes.
Its 729,575 output bytes matched universal-newline decoding exactly.
The original validator recovered **4,920 of 4,920 expected check
values**, and every reconstructed trial field matched its published
value. [The record](results/transport.json) preserves all 192 identities
and byte digests. The previously rejected measurement in the kernel
study remains excluded. These tests assess parsing on new logs, with
the same protocol and line-ending convention.

## Repeat

```sh
python3 -B -m unittest test_streams
python3 -B verify.py --verify
python3 -B replay.py markers --verify
python3 -B replay.py transport --verify
```

The second command uses GCC only for the independent C check. The
two replay commands need the full repository because they read
the kernel trial archives.
