# A small Linux writer for saved plans

The [portable predictor](emit) is a 22,496-byte dynamically linked Linux
x86-64 executable built with GCC on Debian. It uses the same learned
coefficients and support library as [the Python writer](../direct.py).
It accepts one typed plan on stdin and writes an ELF file to stdout.
It cannot read a natural-language prompt or run the result itself.

From `binary-first/natural`, recreate the transactional database example
with no compiler and no Python on the generation path.

```sh
set -eu
work=$(mktemp -d)
portable/emit < portable/plans/assistant/transact.act > "$work/app"
cmp "$work/app" extra/examples/transact/app
chmod 700 "$work/app"
printf 'SET a 10\nBEGIN\nSET a 90\nGET a\nROLLBACK\nGET a\n' | "$work/app"
```

The result is `90` then `10` on separate lines. Use the full checked
distribution or a trusted hash before executing any downloaded binary.

## Moving a new answer

The language model and parser run first. Use a successful `proof.py ask`
output directory as the reference. Replace the example paths and attempt
number with those of the accepted response.

```sh
python3 -B -m portable.export pack result/attempt-1.json my-plan.act
portable/emit < my-plan.act > candidate
cmp candidate result/app
python3 -B proof.py read candidate
```

The last two commands check identity and structure before use. Sending
only the writer and `my-plan.act` to another host requires a separate
trusted channel for conveying the expected digest of the accepted ELF.
An unchecked plan is never a source of approval for execution.

## What the model consumes

The ACT1 format carries a bounded sequence of typed actions, literal
strings and **symbolic action numbers**. Integers use little-endian
order. A four-byte magic is followed by two unsigned 16-bit counts for
the number of actions and nonempty strings. Each nonempty literal is
a 16-bit length and its UTF-8 contents. An action starts with the
zero-based ordinal of an operation in the sorted [signature map](../program.py).
A table or slot takes one byte. A branch target takes two. A value has
a one-byte type followed by a slot (tag 0, one byte), signed number
(tag 1, eight bytes) or text handle (tag 2, two bytes). Zero is the
empty string. There are no native instruction bytes or file offsets
in the action language. The writer rejects inconsistent lengths, bad
slot references, invalid destinations and malformed records before
writing any output.

[export.py](export.py) turns the fitted bit coefficients into groups
of adjacent powers of two. [emit.c](emit.c) evaluates those groups for
each operand and residual. It uses the predicted widths to determine
branch locations and emits an ELF. The library, constant startup and
calling convention are shared. Nothing in the export process trains on
or inspects an application. Both the linked writer and a separate
static build are compared to the independently checked applications
by [catalog.py](catalog.py).

## Evidence and reproduction

* [Guest plan](PLAN.md), [reference image hashes](images.json),
  [boot procedure](guest.py) and [in-guest verifier](init.c).
  The verifier is a separate program built for the experiment. It
  requires the kernel, tool and expected-output inputs. Only the
  two verified executables are included as executable files at boot.
  The program whose bytes are being tested does not exist until the
  writer runs. Only the static writer and generated applications run
  as UID and GID 65534. The supervisor runs as guest PID 1.
* [Portable timing protocol](timing-plan.json). Two warmup rounds and
  24 measured rounds in shuffled order on one pinned CPU. For each
  program time the child process including launch, transferring the
  packed plan and capturing bytes. Also report the enclosing time to
  decode, compare with the original plan, write the file and read it
  back. Verify the complete file outside that timer. There is no
  language model or parsing cost in these numbers.
* Rebuilding the writer and guest tools is development work. It needs
  a compatible GCC toolchain, glibc with static archives, OpenSSL
  development files, and for boots, QEMU and `qboot.rom`. A changed
  compiler may change the hash of the writer without changing its
  outputs. Binary identity checks use the pinned build.

```sh
python3 -B -m portable.export build
for group in assistant autonomous supplement
do
    python3 -B -m portable.catalog "$group"
done
python3 -B -m portable.guest verify
python3 -B -m portable.latency summary
```

Use the existing [kernel restoration instructions](../../apps/REPRODUCE.md#rerun-the-guest-experiments)
from the full repository to prepare the six images. The separate pinned
artifact commit and base kernel are not in the application ZIP. After
restoring the images, return to `binary-first/natural` and run the following.
Use a fresh path for the observation directory.

```sh
TMPDIR=/dev/shm python3 -B -m portable.guest run --images "$d/images" --output "$d/new-observations"
python3 -B -m portable.guest verify --output "$d/new-observations"
```
