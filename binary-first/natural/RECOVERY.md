# Recovering reviewable source

These readers accept the specific Linux x86-64 format described in
[METHOD.md](METHOD.md). Run these commands from `binary-first/natural`.
Choose unused output names.

```sh
python3 -B proof.py read examples/ledger/app
python3 -B proof.py recover examples/ledger/app plain.c
python3 -B readable.py examples/ledger/app structured.c
gcc -std=c11 -O2 structured.c -o ledger
./ledger < examples/ledger/input | cmp - examples/ledger/expected
```

The original English request leaves no traces that need to be queried.
The readers work without a server, model files, traces, a training
database or an answer transcript. They **do** require the known ABI
and matching support library, including its source. The application
itself is reconstructed exclusively from executable bytes and literal
data. No arbitrary ELF binary is loaded or executed by either reader.

## Two useful representations

The [plain C reader](recover.py) follows the machine's operation order
and expresses every transfer as a labelled jump. Inspect the
[recovered ledger program](examples/ledger/recovered.c) starting at
`main`. Each operation can be compared directly with the output of
`proof.py read`. All integer values are 64 bits. Explicit unsigned
operations represent arithmetic wraparound. Service calls retain
the checks, buffering and system-call policy.

The [structured reader](readable.py) tries to show how an engineer might
edit the program. Look at the [same ledger in structured C](examples/ledger/readable.c).
A series of table accesses checks whether a key has been seen, records
first occurrences and updates balances. The second loop prints in
insertion order. The implementation infers local names from how a slot
is written. For example, a slot populated exclusively by `int` may
become `number_3`. Names are hints. An integer can represent either a
number or a text ID at different points in the program.

## Why the transformations preserve the graph

[structure.py](structure.py) first locates backward jumps. A candidate
loop is an interval whose interior has no incoming transfer from outside.
The reader consumes the closing backward edge as a loop tail. A
conditional closing edge becomes a final exit test in an infinite loop.
A transfer to the current loop head or exit becomes a continue or break.
Forward jumps around closed regions become one- or two-arm conditionals
with the appropriate sense of comparison. Incompatible intervals keep
explicit jumps. A bounded recursion depth also permits a conservative
fallback on long inputs.

The reader then reconstructs the edges again from the resulting tree.
It walks statements backwards with a continuation, a current loop header
and a loop exit. An if with two arms contributes two entries and a join
edge. A continue must lead to the enclosing loop head. For each test it
compares the ordered pair of taken and fall-through destinations. Every
decoded action must occur exactly once. A mismatch rejects the lift.
The rendering step separately checks operation order and the number
of branch charges. An unconditional back edge still spends one unit
of fuel even when the generated C has no explicit jump.

The control-flow check is separate from the behavior tests. It does
not prove the correctness of the C compiler, service implementation or
program specification. The tests include both back edges and
irreducible control flow. The [first 16 programs](study/structured-assistant.json)
contain 527 decoded operations and 592 directed edges. They yielded 42
loops and 30 structured conditionals, with eight explicit jumps left.
Each C version was built with GCC and TinyCC and run on all 493 cases.
The registered timing comparison uses the plain recovered C.

```sh
VERIFY_C=1 python3 -B -m unittest test_structure
python3 -B -m study.readability assistant
python3 -B -m study.readability autonomous
```
