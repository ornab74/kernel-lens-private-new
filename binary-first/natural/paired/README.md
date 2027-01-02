# Use the smaller archived model

The 4B instruction model from the [original development runs](../development)
can use the same Linux writer and input checks. Its [matched comparison](PLAN.md)
uses the current manuals and the first answer on every registered request.

## Start locally

Run these commands in `binary-first/natural` on x86-64 Linux. The
[archive](../backup) includes both weight files and the runtime. Use
the following command if you prefer to fetch the smaller model and
runtime from their pinned upstream locations. It verifies every piece
and the complete files.

```sh
python3 -B backup/restore.py "$HOME/.cache/proof-model" --upstream \
  --only q4.gguf llama.tar.gz
python3 -B -m paired.serve "$HOME/.cache/proof-model"
```

The launcher verifies the archive and extracted server, binds a private
Unix socket and supports four concurrent requests. Use Ctrl+C to stop the
foreground service. You may use the same private folder for both models
if there is enough space. The 9B launcher uses `proof.sock` and the 4B
launcher uses `proof-4b.sock`. CPU inference can take several minutes
per answer.

In another terminal try a new batch request. These examples are visible
to the selection logic. The third pair is withheld. A failed check will
leave diagnostic files without a released application.

```sh
d=$(mktemp -d)
printf '0 2 -1 11\n' > "$d/x1"
printf '2\n' > "$d/y1"
printf '%s\n' '-8 6 1' > "$d/x2"
printf '2\n' > "$d/y2"
printf '2 4 6 10 3\n' > "$d/x3"
printf '4\n' > "$d/y3"
python3 -B -m repair.ask ask \
  'Count the even integers in a whitespace-separated signed decimal stream. Print that one count, then a newline.' \
  "$d/result" --socket "$HOME/.cache/proof-model/proof-4b.sock" \
  --case "$d/x1" "$d/y1" --case "$d/x2" "$d/y2" --test "$d/x3" "$d/y3"
```

The [CLI](../repair) can search for a small edit before asking for another
answer. The [interactive CLI](../live) works with the same socket. Neither
repair nor retries are used in the matched comparison.

## Collect and replay

To obtain new observations in a separate directory, use a running 4B
server. An interruption can be resumed by issuing the same run command.
An existing complete archive is immutable.

```sh
d=$(mktemp -d)
python3 -B -m paired.collect run --directory "$d/answers" \
  --socket "$HOME/.cache/proof-model/proof-4b.sock"
python3 -B -m paired.collect verify --directory "$d/answers"
```

For the **published data**, the following checks use saved answers. They
do not contact the server or fetch models. Use [the reference build
tools](../REPRODUCE.md#environment-for-native-replays) for native checks.
The replication phase is optional and can be expensive. The timing summary
recomputes statistics on the stored raw measurements.

```sh
set -e
python3 -B -m paired.collect verify
for kind in batch live
do
    python3 -B -m paired.score "$kind" native
    python3 -B -m paired.score "$kind" rebuild
    python3 -B -m paired.score "$kind" audit
    python3 -B -m paired.score "$kind" replicate
    python3 -B -m paired.measure "$kind" summary
done
python3 -B -m paired.compare
```

To remeasure both targets on an idle host, run these commands with the
same setup as [the original benchmarks](../REPRODUCE.md#repeat-host-timings).
Each command writes new files, preserving the published measurements.

```sh
set -e
d=$(mktemp -d)
for kind in batch live
do
    python3 -B -m paired.measure "$kind" collect --raw "$d/$kind.gz"
    python3 -B -m paired.measure "$kind" summary --raw "$d/$kind.gz" \
      --summary "$d/$kind.json" --create
done
```
