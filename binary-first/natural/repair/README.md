# Repair the model's proposal using examples

On this CPU setup the local language model can take minutes to produce
one response. Some proposals are close enough that it is worth trying
small, deterministic edits first. This experiment measures whether the
time saved comes at the cost of accepting the wrong program.

## Reproduce one decision without downloading weights

The first byte run-length proposal failed at least one of its two
visible examples. The following command replays that unedited response,
tries small changes and tests the accepted result. Run from
`binary-first/natural` on unprivileged x86-64 Linux.

```sh
d=$(mktemp -d)
printf 'aaaBBaa' > "$d/a"
printf '97 3\n66 2\n97 2\n' > "$d/expected-a"
printf '\000\000\n\377' > "$d/b"
printf '0 2\n10 1\n255 1\n' > "$d/expected-b"
python3 -B -m repair.ask replay "$d/runs" study/observations/runs-1.json \
  --case "$d/a" "$d/expected-a" --case "$d/b" "$d/expected-b"
"$d/runs/app" < "$d/a" | cmp - "$d/expected-a"
```

The search interpreted eight proposals before finding a match on this
pair. `search-1.json` records the edit and search costs. Both inputs
were available for selection. They cannot establish correctness on
other data. Use separate `--test input expected` pairs when creating
your own applications. [See the fresh prompt example](../README.md#ask-the-model).

## How selection works

1. Try the language model's answer exactly as given. Reject unsupported
   requests. Keep the original response even if it cannot be parsed.
2. For a syntax or behavior failure, consider [notation repairs](notation.py)
   and [bounded program edits](edits.py) to the available proposals.
   The search gets the responses and the visible byte pairs. It receives
   no task name, reference solution, hidden example or other application.
3. Rank changes using a [bounded evaluator](search.py). Accept only
   an exact match on the examples, then require an independently decoded
   executable to pass those examples again on Linux.
4. If no match is found and the request budget permits, ask the model
   again. If there is a match, stop. Never select another candidate
   after a reserved test fails. A successful invocation saves the native
   program last, after all requested checks succeed.

Give one to eight distinct visible examples, each at most 1 KiB per
stream. Tests are distinct from these and from each other. The replay
form accepts up to four saved response files in order. `--cc gcc` and
`--cc tcc` verify the labelled and structured C recoveries as well.

## Reading the results

The [study plan](PLAN.md) compares attempts before another language call
with attempts after all ordinary retries. An early match can stop a later
call that would have produced a better answer. The analysis counts both
lost and gained successes. Summed request latencies overlap on a concurrent
server. Omitting a request in a replay cannot measure the actual change in
wall time for a different schedule.

This is exploratory work inspired by observed mistakes. The original
model-only results are preserved. An edited solution counts only in the
postprocessed results. The [interactive variant](../live) uses a different
edit budget and checks turn boundaries.
