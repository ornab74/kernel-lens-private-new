# Create a Linux program that waits for your next command

The interactive target runs as one Linux x86-64 process. Commands arrive
on standard input. Each call to `line()` flushes pending output before
waiting for more data. Arrays, strings and scalar values survive between
commands and disappear at exit. A fresh process starts empty.

Start from `binary-first/natural`. Use an unprivileged Linux account and
a temporary filesystem that permits execution. Python 3.12 suffices
for the replay. No language model download or compiler is needed.

## Try the text editor

```sh
d=$(mktemp -d)
printf '%s\n' '[["APPEND paper","paper"],["CUT 3","pa"],["UNDO","paper"],["REDO","pa"]]' > "$d/check.json"
python3 -B -m live replay live/examples/draft/reply.json "$d/result" \
  --case live/examples/draft/session.json --test "$d/check.json"
printf 'APPEND hello\nAPPEND  proof\nUNDO\nREDO\n' | "$d/result/app"
python3 -B roundtrip.py "$d/result/app" "$d/recovered"
live/emit < "$d/recovered/plan.liv" | cmp - "$d/result/app"
```

The expected output is `hello`, `hello proof`, `hello` and `hello proof`
on consecutive lines. Run `"$d/result/app"` directly to type more commands.
On an empty line, Ctrl+D signals EOF. The [request](examples/draft/request.txt)
defines spaces, undo and redo. The final two commands recover a 301-byte
plan from a 13,314-byte executable and independently regenerate the image.

## Ask for a new program

Start the [pinned model server](../README.md#ask-the-model) in another
terminal. Describe a fresh task in ordinary language and give the checker
one or more small example conversations. Specify the input and output
format, including EOF. Here is a separate example for a cumulative
odometer.

```sh
d=$(mktemp -d)
printf '%s\n' '[["3","3"],["-1","2"],["7","9"]]' > "$d/example.json"
printf '%s\n' '[["0","0"],["-4","-4"],["4","0"],["5","5"]]' > "$d/check.json"
python3 -B -m live ask \
  'Start at zero. Each command is a signed decimal integer on a line. Add it to the total and immediately print the new total followed by a newline. End silently at EOF.' \
  "$d/result" --socket "$HOME/.cache/proof-model/proof.sock" \
  --case "$d/example.json" --test "$d/check.json"
```

The new prompt can fail. This example is a usage recipe, outside the
registered panel. Only the selected program is checked on `--test`.
An independent failure prevents release of an executable. Repeat
`--cc gcc` and `--cc tcc` to build and test both recovered C forms
after acceptance. For timings on inputs of your choice, use
[roundtrip.py](../ROUNDTRIP.md).

A session file is a JSON array of `[command, reply]` strings. The verifier
adds one LF to each string. Embed internal newlines in a multiline reply
as `\n`. An empty reply string means a single LF. Each visible session
can have up to 32 turns with 1 KiB each of total input and output.
Use up to eight visible sessions. Verification runs both ordinary and
fragmented writes. Each must receive the expected reply **before the
next command is sent**.

## What is new here?

The [transfer record](transfer.json) binds this target to the batch
target. All learned byte coefficients and the 21-byte startup sequence
are identical. Eight primitive addresses moved, and the library contents
changed to support [interactive reading](line.c). The shared library
still occupies 5,122 bytes. The machine reader checks the entire image
against its ABI, then the [target restrictions](engine.py) require line
input and exclude token and random-access input. The two portable file
signatures are distinct. `live/emit` accepts `LIV1` and
`portable/emit` accepts `ACT1`. Each predicts native bytes and writes
them on stdout without running the program.

The [requests](requests.py), [selection rule](SELECTION.md),
[contracts](cases.json) and [timing protocol](TIMING.md) are distinct
from the generator. Application-specific algorithms are in the model's
answer or the coding assistant's separate response. There is no
application lookup in the request path. Open-pipe behavior is also
checked [inside isolated Linux guests](../portable/EXTENDED.md).

| Program | Input and maintained state |
|---|---|
| [Stockroom](examples/bins) | Inventory, transfers and rejection without partial changes |
| [Editor](examples/draft) | Text, undo history and redo invalidation |
| [Ticket queue](examples/tickets) | Priorities and stable tie breaking |
| [Meter](examples/meter) | Per-name moving time windows with a Spanish specification |
| [Canvas](examples/canvas) | Overlapping rectangles, pixel toggles and multiline output |
| [Median](examples/median) | Signed values, duplicates and deletions with a French specification |
| [Calendar](examples/calendar) | Half-open reservations and cancellation by identifier |
| [Autocomplete](examples/lexicon) | Set membership and lexicographic prefix queries |

These links contain coding-assistant solutions. The local model's
unmodified replies, accepted edits and withheld outcomes are scored
separately. A response that fails any session cannot enter the
interactive distribution.
