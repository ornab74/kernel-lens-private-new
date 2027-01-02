# Proof · Free-form prompts to Linux executables

[Small checkout](REPRODUCE.md#small-checkout) · [Model archive](backup) ·
[How the writer works](METHOD.md) · [C recovery](RECOVERY.md) ·
[Portable writer](portable) · [Evaluation plan](study/PROTOCOL.md)

This experiment accepts an ordinary description of a program. A
language model chooses its operations, memory and branches. A smaller
fitted model predicts the x86-64 instruction bytes. There is no list of
application templates in the request path. An independent decoder
checks the entire image before it can run. The reader can then recover
two equivalent C forms using the shared ABI.

The operations are deliberately bounded. Programs use integer and text
operations, indexed arrays, control flow, standard input and standard
output. The batch target reads to EOF. The interactive target can
respond between commands. A request can fail parsing, give the wrong
behavior or be unsupported. Please check new programs on inputs that
did not help select the answer.

## Choose a starting point

| Goal | Starting point |
|---|---|
| Check the 32 coding-assistant examples locally | `python3 -B verify.py examples` |
| Run a terminal program that replies as you type | [Text editor, booking calendar and six other examples](live) |
| Try a fresh English or multilingual request | [9B setup](#ask-the-model) or [4B setup](paired) |
| Start from a prompt alone and check the same answer later | [One-answer generator](syntax) |
| Search for small changes to a failed model answer | [Automatic edits with example checks](repair) |
| Read an answer that uses an inclusive counted loop | [Optional notation translator](dialect) |
| Start with only the executable and reconstruct readable C | [Image-only round trip and local timings](ROUNDTRIP.md) |
| Inspect unfamiliar data before trusting a working example | [Regenerate any individual replication test](replication) |
| Repeat the benchmarks or recheck a release | [Reproduction guide](REPRODUCE.md) |

## Run a stored answer

Use x86-64 Linux with seccomp and Python 3.12. Run from
`binary-first/natural` in an unprivileged account. Use a new directory
for each result.

```sh
d=$(mktemp -d)
printf 'alpha\t4096\tcode\nbeta\t64\tdata\n' > "$d/in"
printf '1\t4096\n' > "$d/out"
python3 -B proof.py replay study/observations/symbols-1.json "$d/result" \
  --case "$d/in" "$d/out"
"$d/result/app" < "$d/in" | cmp - "$d/out"
python3 -B readable.py "$d/result/app" "$d/structured.c"
```

This replays the saved response without downloading a language model.
The per-program writer invokes no external compiler, assembler or
linker. The action parser and layout logic perform compiler-like work,
and the image includes a prebuilt shared library. Compilers are used
during preparation, independent verification and benchmarking.

## Ask the model

The following commands fetch the pinned 9B model and inference server
from upstream. See [backup](backup) to restore their exact bytes from
the separate GitHub LFS branch. You can also [launch the smaller 4B
model](paired) used in [the development experiments](development).

```sh
python3 -B model.py fetch "$HOME/.cache/proof-model"
python3 -B model.py serve "$HOME/.cache/proof-model"
```

In another terminal, in the same source directory, run a fresh request.

```sh
d=$(mktemp -d)
printf '5 -2 7\n' > "$d/in"
printf '12\n' > "$d/out"
printf '0 -7 3 1\n' > "$d/check-in"
printf '4\n' > "$d/check-out"
python3 -B -m repair.ask ask \
  'Read space-separated integers and print the sum of the positive ones with a newline.' \
  "$d/result" --socket "$HOME/.cache/proof-model/proof.sock" \
  --attempts 2 --case "$d/in" "$d/out" --test "$d/check-in" "$d/check-out"
```

`--case` supplies feedback. `--test` reserves an independent check for
the accepted program. A failed independent check blocks release of the
executable. For a single language proposal with no examples use
`python3 -B proof.py ask 'your request' new-dir --socket PATH`.
That result has only structural checks. Record a concrete input format,
output format and edge conditions in requests where they matter.

## Checkpoint status

The saved study responses in this checkpoint are an in-progress
collection. The scoring code requires the complete collection manifest.
A match on two examples cannot establish whether a program passed the
withheld tests. See the [main plan](PLAN.md), [additional applications](extra/PLAN.md),
[exploratory repairs](repair/PLAN.md) and [interactive experiments](live/PLAN.md).
