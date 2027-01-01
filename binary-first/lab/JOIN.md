# An exact native writer for a missed neural prediction

The direct neural writer can decline a task. On this finite family there
is another way to write a program without any source build. Index all 637
functions of length zero, one or two, ordered by fragment count, body
length and bytes. Keep one canonical instruction body for each. The
index does not contain any of the four-step or longer test answers.

For every intermediate intensity `u`, partition those 637 suffixes by
their output `v`. Each row stores 257 16-bit offsets and 637 16-bit IDs.
One complete index occupies 457,728 bytes. Given a target `y`, consider
a prefix `p`. Five probes, at gray levels 0, 64, 117, 192 and 255,
select the shortest bucket

$$
x^* = \arg\min_{x} |\{s:s(p(x))=y(x)\}| .
$$

The [active probe diagnostic](results/backward.json) motivated the
inclusion of 117. Every suffix outside that bucket disagrees on at
least the selected input. If the bucket is empty we can discard the
prefix. Otherwise compare each remaining composition with the full
256-byte output table. Empty words count as the identity, so the
search includes programs with fewer than four fragments. Equivalent
prefixes or suffixes remain interchangeable on every subsequent input.
This establishes completeness for the chosen depth. Taking the first
solution does not guarantee the shortest combined body.

The native generator accepts a single exact 256-byte request through
standard input, just like [the learned writer](BRAIN.md). For an exact
solution it concatenates the two recognized bodies inside a new scalar
ELF. If no solution exists, it emits the table program with a separate
read-only, non-executable data page. No requested pixel can enter an
executable segment. The decision uses the index alone. It can be used
by itself or after a neural refusal.

Check the index against all 256 columns of every two-step suffix.
Run the writer on all 15,210 held-out responses. Require only arithmetic
solutions on those and compare the exact selected bytes with a second
implementation. Recheck native outputs on the entire input domain.
Also test shorter compositions, inconsistent lengths and nonmonotone
curves. Preserve this baseline even if it beats the neural method.

Before the full run we extended the process test to **every** function
of length zero to four, including all training functions. The second
implementation is the [earlier Python solver](backward.py) with short-code
order. It uses counterexamples in place of the five probe buckets. The
additional fallback tests use the 4,096 [five-step](DEPTH.md) responses
already proven unreachable in four steps and 256 nonmonotone alternating
two-level patterns with a distinct first byte. Each writer
result must match the canonical Python file before running as a filter.
