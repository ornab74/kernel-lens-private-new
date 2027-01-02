# What can I recover from the executable alone?

`roundtrip.py` accepts a complete application from either Proof target.
It needs the installed reader, fitted byte model and trusted ABI definitions.
It never reads the original prompt, model reply, labels, application
directory, symbol table or debugging information. The input file may be
renamed and have no execute permission. The tool recognizes only this
project's two image formats. It does not decompile arbitrary Linux binaries.

## Recover without running a program

Run these examples from `binary-first/natural`. Each call needs a new
output directory. This first example needs Python 3.12 and the checkout.
It has no language model, network or compiler dependency.

```sh
d=$(mktemp -d)
cp live/examples/calendar/app "$d/unknown"
chmod 600 "$d/unknown"
python3 -B roundtrip.py "$d/unknown" "$d/lifted"
cmp "$d/lifted/plan.liv" live/plans/assistant/calendar.liv
cmp "$d/lifted/readable.c" live/examples/calendar/readable.c
```

The library suffix chooses the candidate ABI. The decoder checks all
segments, instructions, jumps, operands, constants, library bytes and
padding. A separate forward prediction must reproduce **every byte**.
Only then does the command save the following files.

| Output | Meaning |
|---|---|
| `operations.txt` | Normalized operations with new names and branch labels |
| `plan.act` or `plan.liv` | Compact typed data for the batch or interactive portable writer |
| `recovered.c` | Standalone C using labels for control flow |
| `readable.c` | Standalone C with reconstructed loops and conditionals where justified |
| `roundtrip.json` | SHA-256 digests, program structure, timings and any execution checks |

The exact round trip is **ELF → typed actions → ELF**. C compilation
can produce different bytes. Its observable behavior is checked
separately. Recovered C includes the known support routines, and cannot
recover original names, comments, source layout or author intent.

## Verify and time your own inputs

Use a trusted checkout on Linux x86-64 with seccomp, an unprivileged user
and an executable temporary filesystem. Adding test data also invokes
the pinned portable writer. It must reproduce the same image in a private
directory before any application execution. The original input path is
never executed. Add `--cc gcc` or `--cc tcc` to build both C versions and
check the same inputs on each build. Remove either option if that compiler
is unavailable. The CLI fails if any requested comparison fails.

```sh
d=$(mktemp -d)
python3 -B roundtrip.py examples/runs/app "$d/batch" \
    --case examples/runs/input examples/runs/expected --rounds 12 --cc gcc --cc tcc
python3 -B roundtrip.py live/examples/calendar/app "$d/session" \
    --session live/examples/calendar/session.json --rounds 12 --cc gcc --cc tcc
```

Repeat `--case input expected` for ordinary file pairs. For a line-based
application, `--session turns.json` checks each reply before sending the
next command. The file uses [the same JSON format as the live CLI](live).
Supplying `--case` to an interactive program instead passes the entire
input stream at once. All expected bytes, status zero, and clean standard
error are required.

These quick measurements help compare programs on a new input. They
include launch, communication and exit, shuffle execution order per
round and retain every sample and order. The interactive measurements
also distinguish the first reply from the median subsequent reply.
`elapsed_ns` covers individual steps in the recovery process. It does
not include the cost of asking a language model. The [registered timing
study](study/TIMING.md) has additional controls and separate raw data.
