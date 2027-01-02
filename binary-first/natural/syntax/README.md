# One prompt and one answer

Ask for an application without giving the generator any examples.
The first pass accepts the ordinary [instruction language](../guide.txt).
If parsing fails, a single pass tries an alternative spelling. An
already accepted image must remain byte-identical. The reader cannot
query a model, a suite of tests or a catalog of programs. It can still
misunderstand a request.

Use `binary-first/natural` as the working directory. Start the [9B](../README.md#ask-the-model)
or [4B](../paired) model. On the command line the socket identifies the
model. Substitute `proof-4b.sock` for the 4B server.

```sh
d=$(mktemp -d)
python3 -B -m syntax "$d/first" \
  --socket "$HOME/.cache/proof-model/proof.sock" \
  --prompt 'One signed decimal integer per input line. Print each running balance on its own line, starting from zero. An empty stream produces no output.'
```

The tool saves `response.json` and `decision.json`. Without tests a
valid response produces `candidate.elf` **without execute permissions**,
the decoded operations, a compact plan and two C sources. A refusal,
clarification or unreadable response produces no application. To try
tests on that same response without generating another answer, run the
following.

```sh
printf '7\n-9\n4\n' > "$d/data"
printf '7\n-2\n2\n' > "$d/expected"
: > "$d/empty"
python3 -B -m syntax "$d/checked" --response "$d/first/response.json" \
  --test "$d/data" "$d/expected" --test "$d/empty" "$d/empty"
```

Only a successful test run releases `app`. You can also specify `--test`
in the original command. The program choice is saved before reading any
test file. A wrong answer cannot trigger selection of a different program.
Add `--cc gcc --cc tcc` to rebuild and recheck both forms of C before
release. These compilers are optional for generating the executable.

## Try it without a language model

This independent example deliberately uses spellings absent from
the normal manual. It sums the numbers from 1 to the input inclusive.

```sh
d=$(mktemp -d)
cat > "$d/reply" <<'JSON'
{"text":"PROGRAM\nn = int(token())\ns = 0\nfor i = 1 to n {\n  s += i\n}\nprint(s)\nnl()\nEND"}
JSON
printf '6\n' > "$d/in"
printf '21\n' > "$d/out"
python3 -B -m syntax "$d/result" --response "$d/reply" --test "$d/in" "$d/out"
printf '10\n' | "$d/result/app"
```

The last line should print `55`. The decision identifies the response
hash, original parse error, converted text, timing and image digest.

## What conversion can do

* The existing [expression and loop readers](../repair/notation.py)
  cover a limited set of declarations, word operators, compound
  assignments, common loop forms and conditional expressions.
* [Inclusive loops](../dialect/translate.py) evaluate both scalar
  endpoints once. `continue` advances the current loop. An active
  loop index cannot be reassigned.
* Initial top-level `a = array(n)`, `a = array of size n`, `a = []`
  and `a = [0] * n` can introduce an implicitly zeroed table. An
  explicit capacity hint must fit the fixed table. It introduces
  no new per-access bound. A subscript such as `array[n]` retains
  its usual meaning of a read. Unrecognized constructs can still fail.
* The original reader verifies the full native image after conversion.
  These conventions may change the meaning the language model intended.
  Read the translated program and use additional withheld examples.

See the [comparison plan](PLAN.md) for chronology, task overlap and
the test boundary. The [separate repair tool](../repair) can use input
examples during selection when feedback is desired.
