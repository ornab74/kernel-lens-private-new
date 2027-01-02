# Check a solution on inputs it has never seen

The [design](PLAN.md) fixes the generators, references and workloads.
The [registry](registry.json) records 102,400 distinct task and input
pairs. This count includes 4,096 sessions containing 194,560 commands.
There were 1,087 draws that repeated a registered or previously generated
input within the same task. They were skipped before executing programs.

## Inspect one input

Start in `binary-first/natural`. Regenerating one case only needs Python
and the source tree. The next command additionally runs the re-emitted
application as an unprivileged Linux process. Indices are zero based.

```sh
d=$(mktemp -d)
python3 -B -m replication.corpus case study queue 318 "$d/one"
python3 -B roundtrip.py examples/queue/app "$d/rebuilt" \
    --case "$d/one/input" "$d/one/expected"
python3 -B -m replication.corpus case live calendar 215 "$d/two"
python3 -B roundtrip.py live/examples/calendar/app "$d/lifted" \
    --session "$d/two/session.json"
```

Replace `study` with `extra` for a supplementary application. For the
interactive target, `input` and `expected` are concatenated LF-delimited
streams. `session.json` preserves the reply boundaries. In the large run,
odd-indexed sessions used fragmented input with CRLF and even indices
used regular lines. The commands in the registry use canonical LF.

## Read or regenerate results

Run `python3 -B -m replication.examine audit all` to check the recorded
program bindings, protocol, individual outcome vectors and group totals.
This is a fast audit. To repeat the actual workload checks run the
following on the [native replay system](../REPRODUCE.md).

```sh
set -e
python3 -B -m replication.corpus check
for group in assistant autonomous supplement repairs live-assistant live-local
do
    python3 -B -m replication.examine replay "$group"
done
```

The `assistant` group contains the 24 batch reference implementations.
`autonomous` covers direct local model successes on the original and
rephrased requests. `supplement` covers direct local successes on the
multilingual supplement. `repairs` covers additional accepted changes,
including variants from the early and late policies. The two `live-`
groups separate the coding assistant from the model with selection.

Each file under [results](results) binds an application to the expected
input/output stream and five outcome vectors. Each vector has one
two-bit result per test. Decode Base64 and inspect the bits in increasing
order from the least significant pair in each byte. Zero means exact
agreement, one a failure and two a timeout. Three is reserved and causes
the audit to fail. This representation preserves every outcome even if
several tests fail in succession. The first failure also gives a case
index for reproduction. For example, the following code counts all
native outcomes for the booking calendar.

```python
from base64 import b64decode
from collections import Counter
import json
from pathlib import Path

f = Path("replication/results/live-assistant/calendar.json")
entry = json.loads(f.read_bytes())
data = b64decode(entry["results"]["native"]["observations"])
print(Counter((v >> bit) & 3 for v in data for bit in (0, 2, 4, 6)))
```

Five successful builds on one input contribute five process observations
but still represent only one contract input. The experiments check
specific program behavior. They provide no coverage estimate for all
valid inputs or for new prompts.
