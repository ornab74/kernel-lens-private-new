# Read inclusive loops in a model answer

The [first response](../study/observations/queue-1.json) for a scheduling
request tried to allocate a worker array and scan it with a counted loop.
The original manual uses implicit tables and `while`. The parser rejected
the response. This optional translator recognizes a few more conventions
without looking up a task, selecting an application or asking a model
again. The same rule also applied to a
[graph problem](../study/observations/regions-1.json).

Run from `binary-first/natural` on Linux x86-64. The following example
uses just the original pair of visible checks. It needs no model download.

```sh
d=$(mktemp -d)
printf '2\n0 4\n0 2\n1 3\n8 1\n' > "$d/in-1"
printf '0 0 4\n1 0 2\n1 2 5\n0 8 9\n' > "$d/out-1"
printf '1\n2 6\n3 1\n' > "$d/in-2"
printf '0 2 8\n0 8 9\n' > "$d/out-2"
python3 -B -m dialect "$d/candidate" \
  --response study/observations/queue-1.json \
  --case "$d/in-1" "$d/out-1" --case "$d/in-2" "$d/out-2"
"$d/candidate/app" < "$d/in-1" | cmp - "$d/out-1"
```

An ordinary answer is tried first. The tool only translates a rejected
answer with an intact program and at least one supported counted loop.
The original response, original error, converted answer and new test
results remain separate. `--prompt '…' --socket PATH` can replace
`--response FILE` for a new request. Provide additional independent tests
with `--test input expected`. Add `--cc gcc` or `--cc tcc` to compile
and check the recovered C files after the native image passes.

## Semantics

```text
for i = 0 to n - 1 {
    if i == skip { continue }
    total = total + values[i]
}
```

The two endpoints are evaluated once. The ascending loop visits every
integer through the upper endpoint. A `downto` loop decrements. Bounds
can use signed integers, scalar variables and basic arithmetic. An empty
range executes no iterations. The index cannot be reassigned in the
body. The converter handles nested loops, `break` and `continue`.
A declaration like `values = array of size n` asserts that the requested
size fits a fixed, initially zero table. It does not restrict future
accesses to indices below `n`. The ABI still enforces the physical table
bounds. See [the fixed design](PLAN.md) for limitations.

The [two translated proposals](proposals) are selected development
examples. The raw model-only results stay unchanged. In particular,
translation never counts as the model writing a correct answer on the
first attempt.
