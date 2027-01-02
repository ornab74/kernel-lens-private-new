# Open-pipe and repaired programs on six Linux releases

The original [guest experiment](PLAN.md) measures the batch writer.
Two additional runs check the interactive writer and any extra batch
answers selected by [local edits](../repair/PLAN.md). Every input plan
must have already passed its full host checks. Different implementations
of the same task remain separate jobs.

* For an interactive job, [the supervisor](interactive.c) creates two
  pipes and starts a fresh child for each conversation. It sends one
  complete command, collects exactly the expected number of bytes and
  compares them before sending another command. A single reply may
  occupy several lines. At the end it closes the pipe, requires EOF on
  output and checks exit status zero. Linux 6.12.123 gets both short
  visible sessions plus the registered long session. The other kernels
  get the short sessions and generated session 15.
* For each verified batch repair and the separate [counted-loop
  examples](../dialect/PLAN.md), use the unchanged [batch supervisor](init.c)
  with both visible inputs and one further contract. Use the full workload
  on 6.12.123 and generated input 23 on all other releases. The guest
  inventory identifies automatic searches with `search-` and translators
  with `dialect-`. The two experiments share one boot per kernel.

The generator cannot see a completed application in the initial
filesystem. The supervisor checks its SHA-256 before enabling execution.
Both the writer and the generated application run as UID and GID 65534.
The QEMU settings, kernel hashes and no-network setup match the original
run. Time in emulation is excluded from the performance results.

## Reproduce

Follow the [image preparation steps](README.md). With the complete
checkout, a quick development check uses only its base kernel and
the smaller set of assistant conversations.

```sh
python3 -B -m portable.extended interactive smoke
```

For a fresh run use an existing working directory `$d` with all six
images in `$d/images` and new output paths. The `verify` operation can
also check the published logs offline without QEMU or any image files.
Omit `--output` to select the published observations.

```sh
for target in interactive repairs
do
    python3 -B -m portable.extended "$target" run --images "$d/images" --output "$d/$target"
    python3 -B -m portable.extended "$target" verify --output "$d/$target"
done
```

Offline verification regenerates the fixture bytes and expected job
inventory, checks their hashes and validates each guest transcript.
Only a new run checks actual guest execution again.
