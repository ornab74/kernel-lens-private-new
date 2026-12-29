# Kernel Lens for Linux 6.12.123

Kernel Lens connects **a particular Linux binary** to its source, the workloads that used that code and the measurements made after a change. Start with [the small workload dashboard](Workload-Results.html), open [the binary and source explorer](Kernel-Lens-Systems.html), or read [the report](REPORT.md). [Methods and limitations](METHODS.md) describes the experiment and the model.

This is an offline research lab. The kernels boot in disposable QEMU machines. The lab does not install a kernel or touch the host bootloader. Treat the builds and patches as experiments requiring review. A lower instruction count in a guest tells you nothing definitive about native wall time, power consumption, production latency or safety.

For a short local demonstration, unpack the companion `Kernel-Lens-Starter.zip` and read its `README.md`. Its compact explorer includes the edited source versions. The full ZIP adds the complete Linux source archive, every recorded module, the larger explorer, build recipes, raw records and replay tests. The optional debug archive supplies the unstripped kernel images.

## Check the formatter with real counter values

The `counters` phase measures the unsigned decimal helper on the x86-64 CPU running the lab. It replays values collected in isolated guests before and after file, SQLite and network operations. The timing covers the extracted C routines in a user-space harness. Linux service throughput and the runtime of a complete procfs read are outside this measurement.

To try a new distribution in the explorer or with `node ask.js`, ask `Show native counters` and then `Estimate formatter 0 0 0 2 1 0 3 5 341 10294`. The default request uses a single preceding space and no padding. For memory fields, try `Estimate formatter padded 1 2 0 2203 2344 121 33321 38119 191291 324634`. Numbers stay on the local machine. The estimate uses the updated model. Inputs far from all observed mixes get a source for comparison and no cost estimate.

The `counter-kernels` phase repeats the kernel experiment when the measured native timing clears its recorded threshold. It evaluates both the isolated digit change and the same substitution with the other reporting edits. New timings on a different machine can produce a different screening decision.

Run `python3 tools/native_counters.py verify` in the full lab to check the two guest logs, both program layouts, the training partition, the prediction lock, every measured group and the subsequent model update. Add `--rebuild` with the recorded GCC toolchain to regenerate both test executables and repeat the boundary checks. [The protocol and controls](METHODS.md#timing-the-decimal-formatter) explain the limits.

In the explorer or the offline command line, use `Show formatter transfer` to see the five-kernel comparison and the error on ten reserved workloads. `Show formatter transfer redis` opens the original projection, two updates and the cost observed across seven groups. `Compare substitution redis` shows both contexts. The [workload table](results/formatter-kernel-jobs.csv) and [raw counts](results/formatter-kernel-blocks.csv) preserve the denominators and group order.

Ask `Show entry scope` to see how checking a C definition affects the four workloads the model selects. `Show entry scope pidstat` shows all four forecasts for one job and the seven-pair measurement used to score them. See [the comparison](METHODS.md#which-functions-should-guide-testing) and [the workload table](results/entry-scope.csv).

Use `Show collector transfer` for a separate test of the same changes in Prometheus Node Exporter. `Show collector transfer combined/netprobe` compares the model with real network scrapes. The [predictions](results/collector-forecasts.csv) and [counts for all seven groups](results/collector-counts.csv) preserve both source contexts. [The study](METHODS.md#transferring-the-formatter-to-node-exporter) explains which five jobs remain after the first paired test.

Use `Show native combination` to compare the combined reporting edit with both parent routines on the x86-64 CPU. Open `Show native combination broadbase/network/memory` for forecasts made before that sample ran. [Timing by sample](results/host-mix-cases.csv) and [the sixteen sweep totals](results/host-mix-sweeps.csv) cover just the extracted C code. [The method](METHODS.md#timing-the-combined-formatter) gives the two denominators.

For the guest kernel, ask `Show mixed formatter` and `Show mixed formatter smaps`. The [design](METHODS.md#choosing-a-combination-from-two-edits) separates the choice of two existing paths from the independent four-kernel experiment. The [selected source](review/linux-6.12.123-fieldmix.patch), [first prediction](models/fieldmix/selection.json), [job results](results/fieldmix-jobs.csv) and [paired counts](results/fieldmix-counts.csv) are included in the full package.

## Compare the workload results

`Workload-Results.html` opens without the source archive. Choose a panel and build, then open a workload to see the before and after counts in every pair. You can filter by name, show scored jobs only or order the rows by forecast error or measured change. **Export data** saves the full selected comparison as JSON. It includes the image digests for source lookup and the trial IDs for recovering the original logs. The filters do not change the totals or the exported file.

The dashboard uses the measured cost sign, so a decrease is negative. The error is the average absolute prediction error in percentage points. The main suite reports this error on ten reserved jobs. The web, monitoring and database panels score every job. **Zram writes** scores six direct transfers. **Zram applications** scores four of five operations. Git generates new files, so the model withheld its prediction. Expand a row to compare the change with a third guest running the original driver. For the no-tracing build, the model has already seen the same jobs with tracing enabled.

The [49-workload comparison](results/wide-workloads.csv) isolates the same pair of wide x86-64 kernels across the main, applications, Node Exporter and PostgreSQL panels. [All 343 paired observations](results/wide-workload-pairs.csv) include the raw kernel and combined counts and trial identifiers. Each trial runs multiple jobs, so this does not represent 343 independent boots.

### Estimate a workload mix

For an example, select **Main suite** and `broadopt`. Open **Estimate a workload mix**. Choose **Clear**, enter 10 repetitions for Redis and two for PostgreSQL backup. Search narrows the job list and keeps earlier selections. **Current panel** restores one run per job in the selected panel. **All jobs** includes every available panel using that same kernel pair. Each selection stays in memory for that comparison until you reload the page.

The calculator multiplies and sums instruction counts before computing percentages. A combination across panels is an estimate using separate guests. The [calculation](METHODS.md#reweighting-recorded-jobs) preserves the original pairings inside each panel and reports the full range. **Save mix** exports your choices, trial IDs and before and after counts. To check a file against its matching full release, run the following from the lab directory.

```sh
python3 tools/workload_weights.py /path/to/kernel-lens-mix-broadopt-standard.json
```

## How much did the first test teach the model?

Choose `broadopt`, `armplusstack` or `rvstack` and ask `Show one test`. The answer lists the one selected job, the earlier builds and their weights, the number of instructions counted in the pair, and the error on ten untouched jobs in this configuration. Compare the error before and after that one test. The usual calibration uses its own guest pair. [Method and limits](METHODS.md#one-new-calibration-job)

## Extract a source file without guessing the build

Identify a shared binary and choose **View shared sources**. The list includes only files for which the very same input artifact has a mapped function entry in every candidate context and every candidate records exactly the same source hash. Identical release paths in unrelated modules do not qualify. If one binary appears under more than one part name in a build, all those names must support that location. **Save evidence** exports the candidate IDs, artifact hashes, verified source paths and the input hashes supporting each path.

```sh
module=builds/base/modules/net/ipv4/netfilter/iptable_nat.ko
node ask.js --binary "$module" --shared-source --json --output common.json
node ask.js --binary "$module" --shared-source --extract net/ipv4/netfilter/iptable_nat.c --output network.c
```

This mode checks the exact recorded file contents. It never chooses a build, propagates performance measurements or accepts a predicted path. An unrecognized input, incompatible file set, ambiguous source version or missing mapping stops extraction. Ordinary single-build lookup still requires an exact context. For large ambiguous sets the JSON list is easiest to inspect in a file.

## Compare the recorded source behind two binaries

In **Source → Compare two binaries**, select one or more files on each side, then choose **Compare sources**. For a quick check, use `builds/base/bzImage` and `builds/stack/bzImage`. The three changes are in `fs/seq_file.c`, `fs/proc/task_mmu.c` and `net/ipv4/proc.c`. Save the comparison and either version of a changed file. The page keeps the binaries on your device.

To see why it helps to include a module, compare these pairs from the full lab folder.

```sh
driver=modules/drivers/block/zram/zram.ko
node ask.js --before builds/broadbase/$driver --after builds/zpages/$driver --json
node ask.js --before builds/broadbase/bzImage --before builds/broadbase/$driver \
  --after builds/broadopt/bzImage --after builds/zpages/$driver --json
node ask.js --before builds/broadbase/$driver --after builds/zpages/$driver \
  --extract drivers/block/zram/zram_drv.c --output zram-example
diff -u zram-example/before.c zram-example/after.c
```

The two modules alone identify the driver edit even though several kernels use each module. Including the two boot images identifies the build pair and reveals all four edited files. The new directory contains the two verified versions and `evidence.json`. The expected `diff` exit status is 1 because the files differ.

An entry mapped only on one side can reflect a configuration choice, inlining or missing debug data. A source comparison omits optimization changes that preserve the source text. Workload figures, where present, describe measured pairs for those exact builds in that order. They cannot assign a gain to an individual line.

## Check whether an edit moved a function

Ask `Show line transfer` for the file and line results. Ask `Line history for seq_put_decimal_ull_width in vmlinux` to see each prediction beside its verified location. Open the evidence under an entry to compare the latest label, the closest previous build and the closest earlier build with the same source bytes. **Export history** saves those predictions and the build identities. Only the confirmed location can open source.

[All groups](results/line-transfer.csv) includes errors, new names, exclusions and the amount of training before each build. [Individual examples](results/line-examples.csv) includes the revised files and examples of disagreement elsewhere. [The method](METHODS.md#learning-to-transfer-source-lines) explains how the choice changes after each build.

## Find a function with no earlier label

Ask `Show first appearances` to open the [study](METHODS.md#first-appearances-in-a-new-build) of previously unseen names. Select a build to compare the guessed line with the name, brace and first token of the function. Transfer rows were projected before registration. Historical rows are development data. Select an example from a transfer row to see the estimate, its score and the verified compiler entry. **Verified history** leads to the recorded source. A high score can still be wrong.

Ask `Show confidence audit` for all three scoring methods. Choose a build, then open its proposed first check to compare the estimate with the compiler label. The [methods](METHODS.md#checking-high-confidence-errors) explain what was fixed before RISC-V. The [full table](results/entry-confidence.csv) includes the precise scores and any missing labels.

The model remembers new labels after each build. [How it saves the file model](METHODS.md#restoring-the-source-ranker) explains the incremental updates and how to check them from scratch.

## Follow a function as the model learns

Ask **Path history for rcu_exp_wait_wake.cold in vmlinux** in the explorer. You can also use **Learning → Follow one function** or choose **File predictions** after looking up a symbol. A row shows the vote before the build supplied its own answer. Expand the votes to see which earlier builds supported that guess. Click a verified location to switch to the right build and read its source. **Export history** saves the predictions, individual votes, verified locations and image and ledger digests as JSON.

In this example the earlier kernels placed a function entry in `kernel/rcu/tree.c`. Two later builds placed it in `kernel/rcu/tree_exp.h`. The first guesses missed the change. For `locality` the closest votes disagreed, so the model withheld its guess. In `tuned` it found a matching example and got the file right. For `plainopt` it missed again. A repeated function name can move between files with different compiler decisions.

Use **Path history for start_kernel** for an example with a consistent label. A function shared between modules has a separate history in each one. To select a module, add `in` and its full `.ko` path. A missing entry may have been inlined, removed or omitted by the build configuration.

## Try it in a browser

1. Save `Kernel-Lens-Systems.html` locally and open it in a current desktop browser. The page contains the measured evidence, the function index and the mapped source. It runs locally without an account or server. Our test browser blocked all file URLs by administrative policy. The automated tests served only this document on a temporary loopback address, then set the browser offline before any interaction. If direct file access is restricted, the Node CLI below works independently.
2. Select a revision in **Build**. Use **Identify binary** with `builds/stack/bzImage` or another included image or module. For matching debug files, use the optional debug archive. Matching uses the exact SHA-256. Unknown binaries receive no attribution. If several revisions share the file, the answer suggests the next file that would narrow the list most. Choose **Add a matching file** or select more than one file when you begin. The same boot image can also accompany different modules.
3. Ask `Which workloads called netstat_seq_show?`, then `Did Redis call it?`. For a source file, ask `Which jobs cover mm/memory.c?` or select **Choose workloads**. The answer reports overlapping function names and estimated replay costs. Try `What got slower?`, `Where is start_kernel?`, `Show coverage` and `Check predictions`. Select a workload to see its observations and estimated effect. The question parser uses a local vocabulary. For a file or symbol, try its literal spelling.
4. In **Source**, attach `Kernel-Lens-Systems-complete.zip` directly or choose `linux-6.12.123.tar.gz` from it to read files beyond the embedded set. Attachment grants local read access to that file only. The viewer compares source hashes and distinguishes compiled code, dependencies, unchanged release files and generated files.
5. Use **Learning** to compare the measured response with the forecast. Changing the budget replays the recorded observations. It does not execute new tests. **Apps** covers separate application panels. Look at the selected build name for each comparison. In the PostgreSQL section, select a job to see all seven groups, its output check and its largest prediction weights. Follow the trace to inspect the original kernel source.
6. In **Compare**, choose a workload or panel, then switch between kernel instructions and the total including userspace. Each dot is one matched pair. Select a row for the original counts. **Save comparison** exports those counts, the image hashes and references to all paired runs.

Ask `Show source ranking for build armbase` to see whether the learner can find the files for new functions with debug locations hidden. Select an example to open its verified source. [Learn how it works](METHODS.md#learning-to-rank-source-files).

Use `Show review order for build armbase` to see which proposed files the tool would check first with a 1% review budget. Try `Show review order 5%` to increase that budget. The answer compares four ways to choose checks. Click a missed example to see the correct file and line. [Review method and limitations](METHODS.md#learning-which-proposed-files-to-review-first).

On `broadbase` or `armstack`, try `Show generated module inputs` or `Show inputs for lib/raid6/raid6_pq.ko`. The latter includes generated data tables even if they have no function entry point. The extra Kbuild evidence is separate from the model predictions.

Ask `Show release inventory` for a breakdown by directory. Select a row to compare primary compiler inputs in each revision. Ask `Which builds compiled mm/memory.c?` to check the recorded evidence for a file. The [full path table](results/release-files.csv.gz) includes regular files outside every measured configuration.

Open `broadbase` and ask `Show review order`, then `Show module ranking`. The model scores new functions before receiving their compiler labels. `Show IOMMU diagnostics` compares the two wide counter configurations. `broadpilot` and `broadcov` are distinct instrumented kernels. Only the latter supplied the wide optimization profiles. [Read the coverage method](METHODS.md#wider-x86-64-configuration).

Choose `builds/broadbase/bzImage`, then add `builds/zpages/modules/drivers/block/zram/zram.ko`. The boot image is shared. The module selects the changed driver. Ask `What changed in zram?` to inspect direct I/O, `zram mounted` to see GNU dd, SQLite and Git on a compressed filesystem, `zram native` to inspect the extracted function’s CPU time or `Show drivers/block/zram/zram_drv.c` to read the change. [Read the module protocol](METHODS.md#a-change-to-a-loadable-module-with-an-unchanged-kernel-image).

Try `Show module ranking for build armstack` to compare the predicted entry lines with the compiler’s labels. Ask `Show filesystem checks` to inspect separate Git and SQLite readback tests. These checks do not change the performance scores.

Ask `Show proc schema` to see how extra drivers change the fields that Linux exposes through `/proc`. Ask `Show inputs for lib/raid6/raid6_pq.ko` for an example that includes generated C code. The [measurement rules](METHODS.md#checking-the-same-output-across-configurations) explain which field differences the comparison accepts.

The release inventory spans the Linux tree. Only specific configurations were linked. The linked set includes code that never ran. GCC coverage, Kbuild dependencies, debug-line mappings and observed function calls answer different questions. A missing call or an absent sample cannot rule out execution.

### Compact page

`Kernel-Lens-Compact.html` carries the same build IDs, function mappings, measurements, comparison data, dependency graphs, model records for the viewer and line maps as the large page. It keeps changed source versions and a selection of measured code embedded. When a mapped upstream file is absent, the Source tab displays its expected hash. Choose the complete ZIP or `linux-6.12.123.tar.gz`. The page verifies the requested version before showing or saving it. The file selection stays on the local machine. The complete page embeds every mapped source version.

The `--html` option in `ask.js` selects either edition. An extracted `linux-6.12.123.tar.gz` beside the script is used by default when needed. You can also supply the ZIP with `--archive`.

## Trace two independent changes

Open `builds/broadopt/bzImage` and `builds/zpages/modules/drivers/block/zram/zram.ko` together. Their intersection selects `joint`. Each file by itself matches multiple systems. Ask `Show joint results` for the seven matched groups or `joint zd_sql` to see the database change under each condition. Look at the driver effect with the ordinary kernel, then with the optimized kernel. A faster combination alone does not establish how much each component contributed.

For the source experiment, ask `Show compiler probes for build armplus`. Each request expands the included files and macros in one compiler input. The explorer shows how many functions it could locate outside the main C file at each budget. Select an example to open the entry reported by GCC. Ask `Show compiler probes 4` to compare the first four requests in each order. This replays the saved test with hidden labels. Its predictions never override a verified location.

## Ask locally with Node.js

Use Node.js 24 or newer from the extracted `kernel-system` directory. The CLI has no npm dependencies and uses the same evidence as the browser.

```sh
node ask.js --list
node ask.js --json 'Path history for rcu_exp_wait_wake.cold in vmlinux'
node ask.js --binary builds/stack/bzImage 'Where is start_kernel?'
node ask.js --binary builds/base/modules/net/ipv4/netfilter/iptable_nat.ko --json
node ask.js --binary builds/stack/bzImage --binary builds/stack/modules/net/ipv4/netfilter/iptable_nat.ko --json 'Where is start_kernel?'
node ask.js --build stack 'Which jobs cover mm/memory.c?'
node ask.js --build armbase 'Show source ranking'
node ask.js --build armbase --json 'Show review order 5%'
node ask.js --build armstack 'Show module ranking'
node ask.js --build broadbase 'Show review order 5%'
node ask.js --build broadbase 'Show module ranking'
node ask.js --build broadbase 'Show generated module inputs'
node ask.js --build broadbase 'Show proc schema'
node ask.js --build broadbase 'Show inputs for lib/raid6/raid6_pq.ko'
node ask.js --build broadbase 'Show inputs for lib/raid6/raid6_pq.ko'
node ask.js --build broadbase --extract @build/lib/raid6/tables.c --output raid-tables.c
node ask.js --build broadcov 'Show IOMMU diagnostics'
node ask.js --binary builds/broadbase/bzImage --binary builds/zpages/modules/drivers/block/zram/zram.ko 'What changed in zram?'
node ask.js --build zpages 'zram mounted zd_sql'
node ask.js --build zpages 'zram native'
node ask.js --binary builds/broadopt/bzImage --binary builds/zpages/modules/drivers/block/zram/zram.ko 'Show joint results'
node ask.js --build joint 'joint zd_sql'
node ask.js --build armplus 'Show compiler probes 16'
node ask.js 'Show confidence audit armplus'
node ask.js 'Show confidence audit rvbase'
node ask.js --build armplusstack 'How did Redis do?'
node ask.js --build rvstack 'Show one test'
node ask.js --binary builds/rvbase/Image 'Release inventory for arch/riscv'
node ask.js --build zpages --extract drivers/block/zram/zram_drv.c --output changed-zram.c
node ask.js --build base 'Show ext4 filesystem'
node ask.js --build stack 'Compare builds for Redis'
node ask.js --build stack 'Show matched comparisons outside reporting'
node ask.js --build base 'Which functions did PostgreSQL call?'
node ask.js --build tuned 'Show PostgreSQL commits'
node ask.js --build adapted 'Compare PostgreSQL builds'
node ask.js --build stack --chat
node ask.js --build stack --json 'Why did the model miss collector?'
node ask.js --build stack --consumers include/linux/mm.h --output readers.json
node ask.js --build stack --extract fs/seq_file.c --output measured-seq_file.c
node ask.js --build base --extract Documentation/admin-guide/index.rst --output guide.rst
```

Repeat `--binary` to require that all files match the same build. If one file is unknown or the known files disagree, the CLI stops. For a shared set, `--json` returns the matches and a suggested next file in `evidence.next`. Choose `--build` explicitly to examine any one of the matches. That selection records your choice and cannot establish which build originally supplied the file. [How the tool chooses another file](METHODS.md#choosing-another-file-to-identify-a-build).

Use `/quit` to leave the chat. `--output` creates a new file and refuses to replace one. If the release archive is elsewhere, add `--archive /path/to/Kernel-Lens-Systems-complete.zip`. Specify `--html` for a separately generated viewer. A mapped path returns the version recorded for that build, including edits. The tool cannot recover arbitrary missing source text or infer intent from stripped machine code.

## Find the evidence

| Location | What to inspect |
|---|---|
| [Results](REPORT.md) and [methods](METHODS.md) | Findings, reversals, scope, data splits and uncertainty |
| [Source patch for the first combination](review/linux-6.12.123-reporting.patch) | Standalone source changes for `stack`, relative to unmodified Linux 6.12.123 |
| `builds/ID/` | Kernel image, modules, source overrides, build identity, section and DWARF index |
| `patches/` and `config/` | Independent patches against the original release, build configurations, input hashes and decision rules |
| `guest/` and `logs/` | Workload definitions, output checks, serial logs, QEMU counts, kernel test results and training data |
| `models/ledger.jsonl` and `models/ID/` | Linked measurement records, selected probes, forecasts, training fits and subsequent updates |
| [Release inventory](results/tree.csv) | Counts of regular files in each area, split by build evidence and observed activity |
| `results/` and `analysis/` | Tables, per-workload records, prior comparisons, source attribution and rebuild evidence |
| `results/matched-effects.csv` and `results/instruction-counts.csv` | Per-job and aggregate effects, plus the raw counts and log path for each measured interval |
| `results/postgres.csv` and `results/postgres-groups.csv` | Database predictions, matched counts and references to each checked run |
| `dependencies/` and `notes/` | Kbuild input graphs and the GCC notes needed to recompute line data |
| `app/`, `tools/` and `tests/` | Viewer source, build and analysis pipeline, functional tests and replay checks |

Each composite patch already contains its source members. Apply **one** matching patch to the original tree. Compiler-guided builds additionally require the recorded profiles, configuration and compiler options. A patch alone cannot reproduce such a binary or its measurements.

## Check the source patches

Use the [reporting patch](review/linux-6.12.123-reporting.patch) for the three reporting edits, the [zram patch](review/linux-6.12.123-zram.patch) for the single driver edit, or the [combined patch](review/linux-6.12.123-joint.patch) for all four edits. Each starts from Linux 6.12.123. The combined patch already contains both individual changes. The measured optimized images also use the compiler settings and profiles specified in the experiment.

Run `python3 tests/review.py` with GNU patch installed. It verifies the release inputs, applies each patch to temporary files with zero fuzz, checks every changed file against the bytes recorded at build time and verifies that either order of the individual patches gives the combined source. The logs under `review/` show Linux's style checks with `--no-tree --no-signoff`. These patches are experimental and have not been submitted upstream.

## Verify the download

Run inside the extracted project. The first command verifies all published project files against the included manifest. The optional separate digest file covers the outer ZIP and debug archive. The hashes check file consistency. An external trust decision about a publisher requires a separate authenticated source.

```sh
sha256sum --quiet -c SHA256SUMS
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python3 tools/learn.py --verify
python3 tests/test_lab.py
python3 tests/test_extra.py
python3 tests/test_learning.py
python3 tests/test_modules.py
python3 tests/test_localizer.py
python3 tests/test_components.py
python3 tests/test_storage.py
python3 tests/test_postgres.py
python3 tests/test_comparisons.py
node tests/shared.js
node tests/compare_sources.js Kernel-Lens-Systems.html
node tests/engine.js Kernel-Lens-Systems.html
python3 tests/identify.py Kernel-Lens-Systems.html --wide
node tests/release.js Kernel-Lens-Systems.html ../Kernel-Lens-Systems-complete.zip
```

For deeper checks use Linux with Python 3.12, NumPy, GNU patch, binutils, gzip, zstd and GCC 14.2 including gcov and gcov-tool. The optional `--coverage` pass regenerates instrumented measurements from the saved counters and notes. It takes appreciably longer and uses temporary disk space. Set `TMPDIR` to a directory with several GiB free. No guest boots are required for these checks.

```sh
python3 tools/verify.py --archive linux-6.12.123.tar.gz --recompute --coverage
```

The optional `kernel-debug.tar.zst` contains unstripped ELF files named `images/ID`. To verify these too, use a fresh directory and a zstd decoder with a 256 MiB window.

```sh
mkdir debug
zstd --long=28 -dc ../kernel-debug.tar.zst | tar -xf - -C debug
python3 tools/verify.py --elf debug/images
```

## Build one x86-64 revision

For a faster replay, `tools/reproduce.py` accepts one registered performance build, an empty destination name and an optional auxiliary tools prefix. It reconstructs that build from the archive and recorded training data, then compares the outputs byte for byte. It does not run a new training or evaluation campaign. Use the Debian environment described below and allow at least 5 GiB of free working space for a compact configuration. Reserve at least 10 GiB for one wider rebuild.

```sh
python3 tools/reproduce.py tuned ../rebuild-tuned -j 4
```

A separate machine can use a compact recipe. The next command exports a recipe containing the patch, configuration, prepared training inputs, compiler adapters and acceptance checks. The recipient supplies the same release tarball and compiler. Each exported recipe has its own README. See [how recorded input locations are restored](METHODS.md#rebuilding-from-compiler-records).

```sh
python3 tools/recipe.py tuned ../linux-tuned-recipe.zip
```

Only entries listed in the report’s **Rebuilding in new directories** table passed the relocated recipe test. Three earlier attempts failed the exact comparison. A [refreshed-profile replay](METHODS.md#which-compiler-settings-belong-to-refreshed-files) used extra inlining on two files. The [source-only replay](METHODS.md#what-happened-in-the-initial-source-only-replay) and [compiler-only replay](METHODS.md#what-changed-when-relocating-the-earlier-compiler-only-build) produced different debug information and build IDs.

These scripts leave the running kernel alone. A successful match ties a new copy to a recorded experiment. It does not establish that the configuration suits another machine.

### Replay the larger builds incrementally

The full project includes a route for reusing a verified `broadbase` build. Run these commands from the extracted project in one session. Use one new destination for the entire sequence. Keep both paths free of spaces and equals signs.

```sh
set -e
work=../rebuild-wide
python3 tools/reproduce.py broadbase "$work" -j 4
python3 tools/wide_replay.py "$work" zpages --from-build broadbase -j 4
python3 tools/wide_replay.py "$work" broadstack --from-build zpages -j 4
python3 tools/wide_replay.py "$work" broadopt --from-build broadstack -j 4
python3 tools/wide_replay.py "$work" joint --from-build broadopt -j 4
```

Each step checks the previous build before compiling, checks the new image and every module, and restores the source tree. Proofs go under `branches/` inside the rebuild directory. A clean build made with a standalone `broadbase` recipe also works. In that case add `--kit /path/to/the/extracted-recipe` to **each** incremental step so Kbuild reuses the same compiler adapter.

## Repeat the experiment

Work in a **new, disposable directory** on an x86-64 Debian 13 system. Allow several hours of CPU time and tens of GiB of temporary storage. Allow at least 4 CPU cores, 16 GiB RAM and 60 GiB free if retaining all intermediate build directories for the wider configurations. Tools used here include Python 3.12 with NumPy 2.3, Node.js 24, GNU make, GCC and G++ 14.2 with their development libraries, binutils, git, GNU core utilities, perl, curl, dpkg-deb, patch, e2fsprogs, zstd, xz, tar and gzip. Guest assembly also uses local Debian files such as the C and Python runtimes and development headers. See `tools/guest.py` and `config/manifest.json` for paths and content hashes. A different host can produce a different guest. Keep the newly measured guest and its own baseline together.

The package lists in `config/` pin additional Debian packages by path and hash. Preparation downloads these packages when missing and unpacks them locally. There is no package installation step. If a version has moved off the mirror, supply the **matching** Debian file in the phase's `debs/` directory, using the lock file's key plus `.deb`. Keep the original project in place while replaying because the release archive is symlinked.

```sh
python3 tools/fresh.py ../kernel-replay
cd ../kernel-replay
export JOBS=4
bash lab/tools/run-lab.sh inputs
bash lab/tools/run-lab.sh base
```

Then run the remaining phases in order. Stop on the first error. Running multiple writers against the same source, object directory or measurement journal can invalidate a replay. Each phase records its own work. Start again in a fresh directory for another independent replay.

```sh
set -e
for phase in screen stack exporter applications coverage guided locality arm64 vmlookup tuned refresh postgres noentry wide wide-opt zram joint counters counter-kernels armplus riscv devices exposure rebuild fieldmix report
do
    bash lab/tools/run-lab.sh "$phase"
done
```

The new results appear under `lab/`. The replay uses the supplied source and configurations, rebuilds the guests and kernels, and measures the tests again. Paths, toolchain builds, scheduling and real guest variation can change the ELF hashes, exact counters, selected candidates and fitted model. Only use a new journal for new evidence. The `--recompute` option above serves a different purpose by replaying the saved observations without recompiling.

## Add one reviewed performance change

Use a completed replay directory with its clean `linux-6.12.123` tree and `objects` directory. Put a unified patch against the upstream release at `lab/patches/mychange.patch`. Create `mychange.json` using `lab/config/round2.json` as a template. Give it a title, group, description, observable behavior contract and primary training job IDs. The runner uses an independent x86-64 kernel, the same application inputs and the same baseline. Use the build environment set by `lab/tools/run-lab.sh`.

```sh
bash lab/tools/run-lab.sh experiment mychange "$PWD/mychange.json"
```

The runner pins the request, applies the source edit only during the build, verifies the resulting image and derives candidate function features from the binary and original training observations. It stops if there is no usable feature. Supply reviewed features only when supported by observed training calls. It measures an initial subset before the complete suite, checks outputs, updates the model history, then writes `lab/Kernel-Lens-mychange.html`. Inspect `lab/models/mychange/screen.json` and the new report even if the change won no performance benefit. A textual contract is a review aid. Add executable checks in a new experimental design before testing a change with semantics outside the existing checks.

To inspect the source proposals before measuring an independent edit, run these commands first. The preview reuses the same build, patch, experiment name and training history when you continue.

```sh
bash lab/tools/run-lab.sh preview-edit mychange "$PWD/mychange.json"
python3 lab/tools/next_lines.py mychange
bash lab/tools/run-lab.sh experiment mychange "$PWD/mychange.json"
```

The preview reads names, module identity, binding and code size from the new symbol table. It uses only earlier verified file and line labels. The file `lab/models/mychange/before-lines.json` contains the digest of every prediction, the previous journal record and examples where an alternative location is in an edited file. These suggestions cannot open or extract a source file. The ordinary experiment records them before learning from the new compiler index, even when you skip the preview. After scoring, ask `Show line transfer` in the new viewer. Additional experiments appear separately from the original six-build comparison.

If the report stage stopped after registering the last independent experiment, use `bash lab/tools/run-lab.sh finish-edit mychange "$PWD/mychange.json"`. The command checks the registration and the original request, completes any pending comparison for the composition study, then rebuilds the reports. It preserves existing measurements. To time source-file learning alone, use `python3 lab/tools/path_cost.py 24 path-cost.json` on a journal with at least 24 entries. The first argument selects the prefix and the second is a new output file.

## Source and licenses

The Linux release retains its own [COPYING](COPYING) and [license files](LICENSES/). New lab code is distributed under GPL-2.0-only as identified in its source. See [GPL-2.0](GPL-2.0) for the license terms. The bundled QEMU plugin header retains its upstream notices. Debian runtime and toolchain packages are obtained separately for replay.
