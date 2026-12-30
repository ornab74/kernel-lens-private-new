# Predicting Linux workload counts from measured execution fields

Given a Linux image, its profile, earlier paired runs and a new reference
run, how closely can we predict the next candidate's instruction count?
This study asks that question for **repeated runs of known builds**.
The practical use is to estimate a repeat measurement while the candidate
suite is still waiting to run.

## Eight fresh pairs of Linux boots

**The field cut mean absolute error by 17.44% relative to the historical
median.** The error fell from 0.105648 to 0.087222 percentage points. The
model was closer on five of eight pairs. Using the new reference total and
the historical mean candidate count already gave 0.088175. The learned
field improved on that simpler method by **1.08%** and won six of eight
pairwise comparisons with it.

![Eight measured changes, field predictions and errors against the historical median](results/forecasts.svg)

All 16 new boots completed the 35 jobs and the control, yielding 560
measured workload intervals plus 16 controls. The measured median across
the eight pairs was **7.307677% fewer guest kernel instructions** for the
existing `tuned` build than for `base`. The median paired difference was
134,829,493 instructions per suite. The largest median job reductions
were in Git indexing, network statistics and compilation.
These counts do not establish a wall-clock speedup. The change in forecast
error measures the model, while the change in instructions compares the
two existing kernel builds.

| Method | Fresh candidate jobs revealed | Mean absolute error (percentage points) |
|---|---:|---:|
| Zero change | 0 | 7.269020 |
| Historical median | 0 | 0.105648 |
| Count mean | 0 | 0.088175 |
| **Field, primary forecast** | **0** | **0.087222** |
| Uniform one-job expectation | 1 | 0.085443 |
| Count mean plus one | 1 | 0.084180 |
| Field plus one | 1 | 0.082588 |

The most inaccurate field prediction was pair 3. The forecast was −7.339750%
and the observed change was −7.072141%. Across the full study, 56 of 280
workload errors exceeded their largest training residual. All eight suite
totals were within the much wider summed range. The range is unsuitable as
a calibrated confidence interval.

The primary advantage held when dropping any one pair. The error reduction
then ranged from 0.008766 to 0.032540 percentage points. Varying the pairing
itself mattered. Of 40,320 possible assignments, 25,824 (64.05%) favored the
field and the difference in error ranged from −0.025590 to +0.027347
percentage points, positive favoring the field. A future replication should
interleave the two builds and randomize their order within each pair.

Open the [frozen forecasts](results/predictions.json), [scored pairs](results/scores.json),
[per-workload contributions](results/fresh-comparison.json) or raw
[reference](results/base) and [candidate](results/tuned) receipts.
The [protocol](#protocol-for-the-eight-new-pairs) explains the timing and
the [verification commands](#reproduce-the-results) reproduce the analysis.

## Extract a field from a kernel

Run these commands from the repository root with Python 3.11 or later.
The offline analysis uses the standard library. No boot, installation,
root privileges or network connection is needed to replay the records.

```bash
python3 -B -m hyperscale.linux_field.catalog \
  kernel-system/builds/tuned/bzImage --output /tmp/tuned-field.json
python3 -B -m hyperscale.linux_field.compare \
  kernel-system/builds/base/bzImage kernel-system/builds/tuned/bzImage --fresh
```

[The extractor](catalog.py) recognizes a build by the file's bytes. A renamed
copy works. The first command includes `base` as the reference. It writes both
workload matrices and the forward and reverse responses. Supply more paths
to analyze more builds, or `--all` for the entire compatible registry.
An unrecognized image or missing evidence stops the requested comparison.

[The comparison](compare.py) accepts two of `base`, `stack`, `locality` and
`tuned` for the seven archived groups. Use `--fresh` with `base` and `tuned`
for the eight new pairs. The output separates measured instruction changes
from archived profile changes. Each group includes `reference`, `candidate`,
`by_job` for build effects and `by_repeat` for any changes in mix.
Add `--output FILE` to save a report.

```bash
python3 -B -m hyperscale.linux_field.compare \
  kernel-system/builds/base/bzImage kernel-system/builds/tuned/bzImage \
  --repeat cc 2 --repeat grep 0
```

Here the candidate compiles twice and skips the search. These are **linear
projections** assuming fixed counts per invocation. The command performs no
new execution. A real second invocation might see warmer caches or different
filesystem state. With reference and candidate counts $B_j,T_j$ and
repetition counts $u_j,v_j$, the report uses the exact decomposition

$$
\Delta I =
\sum_j u_j(T_j-B_j) + \sum_j (v_j-u_j)T_j .
$$

The first term isolates the build change at the old mix. The second prices
the change in work on the candidate. Both terms add to the difference between
the two suite totals. Holding the old mix fixed in the first term assigns the
interaction to the second term.

## How the binary becomes a field

1. [Read the actual boot image](extract.py). Verify the byte count and
   SHA-256, read the Linux setup header and decompress the gzip payload in
   memory. Parse its little-endian x86-64 ELF section table, verify the GNU
   build ID and the executable `.text` length and SHA-256. Save a second
   digest over the complete decompressed ELF.
2. Check the [build registry](../../kernel-system/results/builds.csv),
   [kernel configuration](../../kernel-system/config/linux.config) and
   compiler index. The stripped image supplies the identity and code bytes.
   Its matching index supplies source locations and compiled function sizes.
   Its matching profile boot supplies execution frequencies. A static image
   alone cannot say which workload ran.
3. Match each profile to the image, emulator, firmware, runtime and workload
   checks. Revalidate the original console log and profile archive. Use
   [the existing resolver](../../kernel-system/tools/fields.py) for the
   kernel profiler's 30-character names. If two symbols could explain the
   same name, retain the count under `unknown`. Missing source or size
   information and names with no unique built-in match also go there.
4. Group the remaining calls by top-level source directory and compiled
   function size in bytes. The bands are 1–64, 65–256, 257–1,024 and above
   1,024. A channel such as `fs/le256` measures entries into filesystem
   functions in the second band. This is an aggregate workload model.
   It does not reconstruct an instruction-level dependency graph.

Let $H_{jc}$ count entries from workload $j$ into channel $c$. The graph has
one input per workload, one node per channel and a sum at the output. For
the repetition vector $u$, the forward calculation and the reverse
sensitivity are

$$
h_c=\sum_j u_j H_{jc}, \qquad
F=\sum_c h_c, \qquad
\frac{\partial F}{\partial u_j}=\sum_c H_{jc}.
$$

The [signed solver](../field_response.py) compares the old and new matrices,
checks that all channel contributions sum to the change in total entries,
and checks the reverse sensitivities against the raw row sums. Unresolved
entries contribute to these totals. They never receive a learned slope.
Profile entries and guest instructions have different units. Compiler
inlining alone can remove entries while keeping the work.

## How the estimator learns

The [earlier replay](../FIELD_CALCULUS.md) used separate source and compiler
measurements and estimated their interaction. This experiment forecasts the
candidate **count** for each workload, then forms one ratio from the totals.
That distinction matters when the reference count varies across boots.

For each workload, let $p_{jc}$ be the smaller fraction of profile mass
in the two builds for a shared, resolved channel. The implementation rounds
down to millionths. Unresolved mass remains in both denominators.

$$
p_{jc}=\min\left(
\frac{H^B_{jc}}{\sum_d H^B_{jd}},
\frac{H^T_{jc}}{\sum_d H^T_{jd}}
\right).
$$

For training group $g$ and job $j$, subtract that job's training mean on
each build. Write $D_{gj}=B_{gj}-\bar B_j$ and $E_{gj}=T_{gj}-\bar T_j$.
With $C$ active channels, the [model](model.py) fits a separate weighted
ridge slope per channel. The penalty is the total centered reference
variation divided by the number of active channels.

$$
\lambda=\frac{1}{C}\sum_{g,j} D_{gj}^2,\qquad
\beta_c=\frac{\sum_{g,j}p_{jc}D_{gj}E_{gj}}
{\lambda+\sum_{g,j}p_{jc}D_{gj}^2}.
$$

When all reference counts are constant, the slopes default to zero. Positive
and negative slopes both propagate through the graph. For a new reference
run $B^*$, the input is the deviation of each workload from its own mean.
The graph routes it through the learned coefficients to the new count
estimate and the suite prediction.

$$
\widehat T_j=\bar T_j+(B^*_j-\bar B_j)\sum_c p_{jc}\beta_c,
\qquad
\widehat y=100\left(\frac{\sum_j\widehat T_j}{\sum_j B^*_j}-1\right).
$$

These slopes measure historical co-variation across paired boots. They do
not establish that a channel caused a change. The code uses exact rational
arithmetic after share quantization, checks the forward sum against the
adjoint calculation and rounds reports to 12 decimals.

### Which comparisons are fair?

- **Historical median** is the median of the training groups' suite percentage
  changes. It needs no new measurement.
- **Count mean** uses the historical mean candidate count divided by the
  current reference total, with the same percentage conversion. It uses the
  same new reference run as the field. Comparing these two methods measures
  the extra value of the learned adjustment.
- **Field** sees the full new reference run, the fixed profiles and the
  training groups. It sees zero new candidate results at forecast time.
- **Field plus one** replaces a single estimate with the corresponding
  observed candidate count. The reverse calculation ranks jobs by the
  largest absolute training residual times suite sensitivity at equal cost.
  The summed residual range is a heuristic, with no guaranteed coverage.
  **Count mean plus one** gets the same measurement. **Uniform one** is the
  mean absolute error over all 35 possible one-job replacements in the field.
  These are retrospective simulations using the completed runs.
- **Zero** predicts no percentage change. All model errors use absolute
  differences in percentage points, averaged over pairs.

## Use one new reference run

The [single-run command](forecast.py) takes a candidate image and a
directory holding the reference guest's `trial.json`, `serial.txt` and
`counters.csv`. It checks the guest's image, runtime, outputs and counters,
excludes the archived training trials and fits from the seven historical
groups for the named comparison. It can run before the new candidate boots.

```bash
python3 -B -m hyperscale.linux_field.forecast \
  kernel-system/builds/tuned/bzImage hyperscale/linux_field/results/base/01
```

For the first fresh guest this predicts **−7.306758%** relative to its
measured reference. The historical median is −7.259384%. The command breaks
the estimate down by job, including the signed adjustment from the training
mean. The proposed next measurement is `gitindex`. The ranking is fixed for
this fit because the residual ranges and costs are the same across forecasts.

Choose training data with `--panel`. Each comparison uses `base` as the
reference. An image can have profile evidence without seven matched groups.
In that case extraction works and forecasting declines the request.

| Panel | Candidate builds |
|---|---|
| `tuned` (default) | `stack`, `locality`, `tuned` |
| `adapted` | `tuned`, `adapted` |
| `formatter-transfer` | `digits`, `stack`, `pairwrite`, `reportpair` |

## Recorded fields and historical performance

The [full catalog](results/catalog.json) contains 14 compatible x86-64 Linux
6.12.123 images. Each has a separate measured profile for the 35 standard
jobs. The 490 workload rows contain 391,289,091 entries, including 1,027,250
unresolved entries (0.26%). The selected configuration excludes the wider
kernel builds and other architectures. The four images used to develop the
estimator are also in [the frozen field record](results/fields.json).

| Build | Profile entries | Unknown | Change from base | Links |
|---|---:|---:|---:|---:|
| `base` | 29,360,230 | 79,090 | 0 | 1,328 |
| `stack` | 29,223,421 | 79,075 | −136,809 | 1,331 |
| `locality` | 23,760,021 | 52,479 | −5,600,209 | 1,265 |
| `tuned` | 23,958,639 | 52,480 | −5,401,591 | 1,273 |

Each of these graphs has 76 nodes, with 35 workload inputs, 40 channels
including `unknown` and one total. The candidate and reference have 38
active shared channels in the fit. [Per-channel and per-job responses](results/profiles.json)
make the accounting reproducible.

### The original split

For `base` versus `tuned`, fitting on groups 1–4 and scoring groups 5–7
gave **0.027784** percentage points of mean absolute error for the field
and **0.057669** for the historical median. The simpler count mean was
slightly better at **0.026595**. With one revealed job, the older interaction
method scored 0.077009 and the new method scored 0.026466. The methods use
different inputs. See [the full replay](results/archive.json) and
[the earlier experiment](../FIELD_CALCULUS.md).

### All nine archived comparisons

[The broader replay](transfer.py) checks 84 distinct historical guests
against their raw counters and the published workload index. For each
comparison the estimator is refit with the same rule for each of the 35
possible four-group training sets. The other three groups supply the
outcomes. All values below are mean absolute errors in percentage points,
averaged over splits. The final column counts splits in which the field
beat the historical median before revealing a candidate job.

| Experiment / candidate | Median | Count mean | Field | Field plus one | Wins / 35 |
|---|---:|---:|---:|---:|---:|
| adapted / adapted | 0.086817 | 0.050397 | 0.049377 | 0.039423 | 32 |
| adapted / tuned | 0.079190 | 0.048002 | 0.049350 | 0.044624 | 31 |
| formatter-transfer / digits | 0.089747 | 0.085687 | 0.085362 | 0.069181 | 20 |
| formatter-transfer / pairwrite | 0.087570 | 0.076782 | 0.078053 | 0.064675 | 26 |
| formatter-transfer / reportpair | 0.063091 | 0.067838 | 0.070754 | 0.059999 | 14 |
| formatter-transfer / stack | 0.159016 | 0.094896 | 0.081411 | 0.078790 | 34 |
| tuned / locality | 0.130181 | 0.086153 | 0.090961 | 0.047295 | 30 |
| tuned / stack | 0.073199 | 0.092132 | 0.086378 | 0.062713 | 13 |
| tuned / tuned | 0.114704 | 0.039555 | 0.037246 | 0.033328 | 35 |
| **Equal weight per comparison** | **0.098168** | **0.071271** | **0.069877** | **0.055559** | |

The field beat the historical median in seven of nine comparisons and
the count mean in five. The two `stack` rows even disagree on which method
beats the median. This limits what one archive can tell us about future
boots. The [split records](results/transfer.json) overlap heavily. The same
groups recur in multiple splits, and several candidates share reference
guests. The archive informed model development. It cannot supply 315
independent trials or establish accuracy on an unseen build.

## Protocol for the eight new pairs

1. Fit once on all seven historical `tuned` groups. The
   [protocol](results/protocol.json) records source hashes, field and
   training hashes, channel slopes, residual ranges and the evaluation rule.
   It was pushed in [9a63e41](https://github.com/ornab74/kernel-lens-private-new/commit/9a63e41).
2. Start eight new [reference guests](results/base) in two batches with up
   to four concurrent workers. Verify all 35 jobs plus the `noop` control in
   each guest. Freeze the 280 job forecasts and the eight trial identifiers
   in [predictions.json](results/predictions.json). This file reached GitHub
   in [5a7a7b7](https://github.com/ornab74/kernel-lens-private-new/commit/5a7a7b7)
   before starting any new candidate guests.
3. Boot `tuned` eight times. All guests use the standard x86-64 runtime,
   QEMU 10.0.13 TCG, one virtual CPU, 1,536 MiB RAM, a temporary disk snapshot
   and no external network. The [workloads](../../kernel-system/guest/cases.tsv)
   include GCC, Git, SQLite, Redis, ext4, local sockets and process monitoring.
   The [counter plugin](../../kernel-system/tools/counter.c) counts guest
   instructions within supervisor markers, classifying high-half execution
   as kernel work. The `noop` control checks the intervals and is excluded
   from all totals.
4. Match guests by their preassigned number regardless of completion order.
   Check image and runtime identity, output checks, console logs, counter
   hashes, marker intervals and trial uniqueness. Recreate the predictions
   and compare them byte for byte before opening candidate outcomes in
   [the scorer](study.py). The primary endpoint is field versus historical
   median mean absolute error over all eight pairs.

The earlier profile boots provide the field weights. Fresh measurement
boots collect instructions separately, keeping profiler overhead out of the
target. Four initial setup runs of the reference were stopped when their
temporary directories proved inaccessible across command sessions. They supplied no
data to the fit, forecasts or scores. The collector now copies each set of
raw observations into the results directory before discarding the snapshot.

Because all reference runs precede the candidate runs, drift and the pairing
rule could affect this small comparison. The [independent check](audit.py)
reads the console order and raw CSV counts directly, refits in decimal
arithmetic, checks every locked workload estimate and recomputes all three
main errors. It also drops one pair at a time and enumerates the 40,320
assignments of the same eight candidate totals to the same reference runs.
These are sensitivity checks. Only the original eight pairs count as data.

## Reproduce the results

The first three commands below regenerate the primary evidence in memory,
check the guest records and compare the full catalog and all nine archive
comparisons against their saved JSON. The next two check the arithmetic and
figure. The test command includes the earlier compiled filter experiment
when a C compiler is available.

```bash
python3 -B -m hyperscale.linux_field.study verify
python3 -B -m hyperscale.linux_field.catalog --all --verify hyperscale/linux_field/results/catalog.json
python3 -B -m hyperscale.linux_field.transfer --verify
python3 -B -m hyperscale.linux_field.audit
python3 -B -m hyperscale.linux_field.figure --verify
python3 -B -m unittest discover -s hyperscale -p 'test_field*.py' -v
```

### Run a separate measurement campaign

Use a fresh x86-64 lab prepared through the `inputs` phase in the
[replay instructions](../../kernel-system/README.md#repeat-the-experiment).
The raw guest filesystem, initramfs and executable QEMU plugin are rebuilt
separately from the Git checkout. Check the resulting `ordinary/runtime.json`
against the [recorded runtime](../../kernel-system/config/runtime.json).
The experiment also checks the emulator and firmware against the archived
trial. A different runtime requires its own compatible training history.

From the repository root, set `LAB_WORK` to the absolute replay directory
containing `ordinary` and `host`. Use a new destination for every campaign.
The collector refuses to replace a build directory. The study commands
refuse to overwrite a differing report.

```bash
set -eu
host="$LAB_WORK/host/local/usr"
export PATH="$host/bin:$PATH"
export QEMU_DATA="$host/share/qemu"
export LD_LIBRARY_PATH="$host/lib/x86_64-linux-gnu"
runtime="$LAB_WORK/ordinary"
out=$(mktemp -d)
echo "$out"
python3 -B -m hyperscale.linux_field.study prepare "$out"
python3 -B -m hyperscale.linux_field.collect base "$runtime" "$out"
python3 -B -m hyperscale.linux_field.study predict "$out"
sha256sum "$out/predictions.json"
```

Save the predictions and their digest before collecting the candidate.
Continue in the same shell.

```bash
python3 -B -m hyperscale.linux_field.collect tuned "$runtime" "$out"
python3 -B -m hyperscale.linux_field.study score "$out"
python3 -B -m hyperscale.linux_field.study verify "$out"
python3 -B -m hyperscale.linux_field.audit "$out"
python3 -B -m hyperscale.linux_field.figure "$out"
```

The default is four workers. Add `--workers 1` to either collection command
to limit parallelism, or `--scratch DIR` to place temporary disks on a
different filesystem. Each boot has a 1,200-second timeout. A new campaign
can produce different counts and a different winner. The stored verification
targets are for the original campaign only.
