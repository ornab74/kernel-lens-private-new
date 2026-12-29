# Linux workload results

The kernel and application tables show instruction cost in QEMU. **Negative values mean fewer events.** Sections labeled native report CPU time for extracted helpers. None of these measurements establishes production latency.

## Matched workload comparisons

[Explore the workload results](Workload-Results.html) to inspect individual pairs and compare predictions with measured costs.

Each row compares fresh guests with the same configuration and inputs on both sides. The median, range and number of reductions use group totals. The last cost column includes userspace.

### Main panel

| Treatment | Build / reference | Kernel | Kernel range | Fewer | With userspace | Fewer |
|---|---|---|---|---|---|---|
| Three edits | stack / base | -1.439% | -1.602% to -1.311% | 9/9 | -0.361% | 9/9 |
| Three edits on Arm64 | armstack / armbase | -1.965% | -3.014% to -1.262% | 7/7 | -0.394% | 7/7 |
| Three edits with extra drivers | broadstack / broadbase | -1.412% | -1.518% to -1.309% | 7/7 | -0.327% | 7/7 |
| Edits and compiler with extra drivers | broadopt / broadbase | -7.472% | -7.561% to -7.352% | 7/7 | -1.749% | 7/7 |
| Compiler only | locality / base | -6.245% | -6.341% to -6.008% | 7/7 | -1.419% | 7/7 |
| Edits and compiler | tuned / base | -7.259% | -7.459% to -7.203% | 7/7 | -1.668% | 7/7 |
| Refreshed compiler profiles | adapted / base | -7.387% | -7.528% to -7.305% | 7/7 | -1.703% | 7/7 |
| Edits and compiler without entry tracing | plainopt / plainbase | -7.125% | -7.230% to -7.019% | 7/7 | -1.612% | 7/7 |

### Seven applications

| Treatment | Build / reference | Kernel | Kernel range | Fewer | With userspace | Fewer |
|---|---|---|---|---|---|---|
| Three edits | stack / base | +0.055% | -0.072% to +0.136% | 2/7 | +0.014% | 2/7 |
| Edits and compiler with extra drivers | broadopt / broadbase | -6.155% | -6.371% to -5.743% | 7/7 | -0.666% | 7/7 |
| Compiler only | locality / base | -5.927% | -6.844% to -5.775% | 7/7 | -0.647% | 7/7 |
| Edits and compiler | tuned / base | -5.988% | -6.050% to -5.572% | 7/7 | -0.652% | 7/7 |
| Refreshed compiler profiles | adapted / base | -6.027% | -6.434% to -5.661% | 7/7 | -0.658% | 7/7 |
| Edits and compiler without entry tracing | plainopt / plainbase | -5.692% | -5.868% to -5.245% | 7/7 | -0.613% | 7/7 |

### Node Exporter

| Treatment | Build / reference | Kernel | Kernel range | Fewer | With userspace | Fewer |
|---|---|---|---|---|---|---|
| Three edits | stack / base | -5.801% | -7.622% to -5.113% | 7/7 | -0.375% | 7/7 |
| Edits and compiler with extra drivers | broadopt / broadbase | -11.325% | -12.332% to -10.140% | 7/7 | -0.822% | 7/7 |
| Compiler only | locality / base | -6.330% | -9.513% to -4.775% | 7/7 | -0.323% | 7/7 |
| Edits and compiler | tuned / base | -12.564% | -13.175% to -9.399% | 7/7 | -0.788% | 7/7 |
| Refreshed compiler profiles | adapted / base | -12.096% | -13.347% to -11.573% | 7/7 | -0.718% | 7/7 |
| Edits and compiler without entry tracing | plainopt / plainbase | -13.172% | -16.083% to -11.423% | 7/7 | -0.756% | 7/7 |

### PostgreSQL

| Treatment | Build / reference | Kernel | Kernel range | Fewer | With userspace | Fewer |
|---|---|---|---|---|---|---|
| Three edits | stack / base | -0.170% | -0.350% to +0.123% | 5/7 | -0.024% | 4/7 |
| Edits and compiler with extra drivers | broadopt / broadbase | -5.679% | -6.145% to -5.365% | 7/7 | -0.761% | 7/7 |
| Compiler only | locality / base | -5.941% | -5.995% to -5.510% | 7/7 | -0.797% | 7/7 |
| Edits and compiler | tuned / base | -5.817% | -6.115% to -5.629% | 7/7 | -0.797% | 7/7 |
| Refreshed compiler profiles | adapted / base | -5.758% | -6.090% to -5.486% | 7/7 | -0.783% | 7/7 |
| Edits and compiler without entry tracing | plainopt / plainbase | -5.276% | -5.436% to -5.040% | 7/7 | -0.710% | 7/7 |

### Formatter variants

| Treatment | Build / reference | Kernel | Kernel range | Fewer | With userspace | Fewer |
|---|---|---|---|---|---|---|
| Single digit | digits / base | -0.325% | -0.471% to -0.087% | 7/7 | -0.066% | 7/7 |
| Paired store | pairwrite / base | -0.177% | -0.400% to -0.041% | 7/7 | -0.046% | 6/7 |
| Paired store with reporting edits | reportpair / base | -1.344% | -1.440% to -1.281% | 7/7 | -0.301% | 7/7 |

### Replacing the digit edit

| Treatment | Build / reference | Kernel | Kernel range | Fewer | With userspace | Fewer |
|---|---|---|---|---|---|---|
| Paired store | pairwrite / digits | +0.149% | -0.116% to +0.326% | 2/7 | +0.028% | 2/7 |
| Paired store with reporting edits | reportpair / stack | +0.101% | -0.107% to +0.278% | 2/7 | +0.022% | 2/7 |

### Formatter changes in Node Exporter

| Treatment | Build / reference | Kernel | Kernel range | Fewer | With userspace | Fewer |
|---|---|---|---|---|---|---|
| Paired store | pairwrite / digits | -0.881% | -2.386% to +3.040% | 4/7 | -0.097% | 6/7 |
| Paired store with reporting edits | reportpair / stack | -0.222% | -2.054% to +1.378% | 4/7 | +0.051% | 3/7 |

### Did the larger x86-64 build improve every workload?

The comparison of `broadopt` with `broadbase` covers 49 individual workloads. Kernel instruction counts were lower in all seven pairs for **49 of 49** workloads. Including userspace, **49 of 49** met the same criterion. The 343 workload comparisons came from 56 guest boots. Jobs in a guest share an environment, so they are not independent trials. There is no single average across the four panels. The mix of work matters.

[Per-workload medians and ranges](results/wide-workloads.csv) · [Every before and after count with trial IDs](results/wide-workload-pairs.csv)

**Source changes** had lower median kernel counts on 16 of 35 jobs across all of stack, armstack, broadstack. On 2 jobs the median rose across these builds. The other 17 jobs varied in direction or tied. These signs include changes close to zero.

**Combined changes** had lower median kernel counts on 35 of 35 jobs across all of broadopt, tuned, plainopt. On 0 jobs the median rose across these builds. The other 0 jobs varied in direction or tied. These signs include changes close to zero.

The compiler-only main comparison uses the repeated control in the combined experiment. The initial compiler screening estimate is listed separately. The PostgreSQL and combined experiments reuse controls within groups. Treat those rows as related. Raw counts from different configurations are never added together. [Matched effects](results/matched-effects.csv) show each job. [Measured intervals](results/instruction-counts.csv) include raw counts and log paths.

## Selected x86-64 source changes

The selected kernel combined mib, digits, smaps. Across 9 matched pairs the median cost change was **-1.44%**. Counting guest userspace too, it was **-0.36%**. Outside monitoring and system utilities the median was -0.018%. Observations fell on both sides of zero.

A pair uses a new guest for each kernel, with the same application inputs and a clean disk snapshot. The ranges below show the minimum and maximum observed in these pairs.

| Panel | Median | Minimum | Maximum | Pairs with fewer events |
|---|---|---|---|---|
| All 35 jobs | -1.439% | -1.602% | -1.311% | 9/9 |
| Kernel plus userspace | -0.361% | -0.399% | -0.323% | 9/9 |
| 21 jobs outside reporting | -0.018% | -0.230% | +0.155% | 6/9 |
| 25 training jobs | -1.387% | -1.600% | -1.162% | 9/9 |
| 10 held-out jobs | -1.633% | -1.839% | -1.437% | 9/9 |

The largest median increase was +0.92% for SQLite temporary database. No median increase crossed the 2% review threshold.

The original training set determined which changes were combined. The selection retained 3 of the 5 initial source candidates. The remaining experiments use separate comparisons.

## Independent changes

Each row compares with the original x86-64 kernel. The first five source screens used the same original runs. Read the combined result above for the separate fresh-pair confirmation.

| Experiment | Primary training median | Training panel | All jobs | Outside reporting | Qualified |
|---|---|---|---|---|---|
| Network counter rows | -25.47% | -0.95% | -0.89% | +0.07% | Yes |
| Single-digit reports | -1.94% | -0.24% | -0.34% | +0.01% | Yes |
| Memory accounting | -2.03% | +0.02% | -0.05% | +0.09% | Yes |
| File mapping walk | -0.40% | -0.21% | -0.30% | -0.25% | No |
| Page release batches | +0.02% | -0.05% | -0.08% | -0.06% | No |
| Profile-guided compilation | -3.97% | -3.95% | -4.08% | -3.81% | Yes |
| Profile-guided inlining | -5.87% | -6.13% | -6.23% | -5.91% | Yes |
| Page lookup in map operations | -0.20% | -0.17% | -0.23% | -0.19% | No |
| One-byte separator and digit | -0.82% | +0.08% | -0.02% | +0.27% | No |
| Network reporting with paired stores | -2.71% | -1.28% | -1.30% | +0.02% | Yes |

**vmlookup startup check.** The first two-CPU audit stopped producing serial output before guest initialization. We stopped it after 609 host seconds and retained the [serial log](rejected/vmlookup-startup-01/serial.txt). An independent boot of the same image with the same inputs completed all workload checks and verified the swap readback. The cause of the stall is unresolved. The stalled boot supplied no workload counts. This change did not advance to the selected kernel.

## Which object files changed?

We compared all 2,980 source-linked object files in the combined build with its locality compiler control. 123 matched byte for byte. Another 2,853 matched after removing debug information from temporary copies. The GCC adapter records source paths for reproducible builds and appears in compiler metadata.

The remaining differences involved 3 objects from edited files, 1 boot objects and 0 other objects. The [object comparison](results/tuned/object-control.json) names them. This comparison is separate from the comparison of unmodified kernel images and modules.

## Follow-up combination

Training selected mib, digits, smaps, locality. Its 7 fresh x86-64 pairs gave a median kernel cost change of **-7.26%**, with -5.90% outside reporting and -1.67% including userspace. The two combinations each have their own comparison with the original kernel.

### How much did the source changes add?

The same 7 groups include fresh original, compiler-only and combined kernels. The combined build excludes pre-edit profiles for the modified files. The difference from compiler-only therefore includes both the source edits and the effect of withholding those profiles.

| Reference | Compared build | Kernel | Outside reporting | With userspace | Kernel range |
|---|---|---|---|---|---|
| base | tuned | -7.259% | -5.905% | -1.668% | -7.459% to -7.203% |
| base | locality | -6.245% | -5.936% | -1.419% | -6.341% to -6.008% |
| base | stack | -1.440% | -0.032% | -0.321% | -1.492% to -1.205% |
| locality | tuned | -1.193% | -0.148% | -0.260% | -1.328% to -1.022% |
| stack | tuned | -6.027% | -6.053% | -1.381% | -6.136% to -5.817% |

Each row is a direct comparison between two kernels in the same groups. The [individual counts](results/tuned/components.json) and [per-group cost changes](results/component-pairs.csv) preserve both comparisons and dispersion.

The source-only build in each group has exactly the same edited source. The excess cost over the sum of the two separate effects was **+0.360 percentage points** of the original kernel cost, with a range of +0.055 to +0.514. Positive values mean fewer savings than a simple sum predicts. We compute the [interaction](results/interaction.csv) from counts within each group before taking the median.

## Retraining after the source edits

The first combination suppressed pre-edit feedback for changed files. A fresh instrumented build repeated the 25 training jobs on the new source. GCC then used the matching branch profiles for 3 edited objects. For 2,976 other source-linked objects the SHA-256 digests matched. The build also regenerated 1 objects with changed [boot offsets](results/adapted/boot-offsets.json).

Each trial started three new guests with matching inputs. The refreshed kernel has one measurement in each group. That same observation is compared with each reference in this table.

| Reference | Groups | Kernel | Outside reporting | With userspace | Kernel range |
|---|---|---|---|---|---|
| Original kernel | 7 | -7.387% | -5.894% | -1.703% | -7.528% to -7.305% |
| First combination in the same group | 7 | -0.136% | +0.008% | -0.025% | -0.177% to +0.081% |

The second row isolates the added value of refreshing the changed code. Small changes may fall within run-to-run variation. The [paired comparisons](results/adapted/paired-refresh.json) include every job in each group.

## Control without function-entry tracing

Removing function-entry tracing can change the instruction cost of a function call. Both control builds have CONFIG_FUNCTION_TRACER disabled. Their [configuration changes](review/entry-config.diff) include dependent options. Their measurements use the same guest programs and the same counter as the main comparison.

The test repeated the follow-up combination with the original training profiles. GCC accepted feedback in 432 objects and used its fallback for 9. The inlining adjustment was accepted for 46 of 46 targets. The Kbuild checks found no function-entry instrumentation flags in the 2,924 reference and 2,924 changed C compilation commands. The residual model uses the original traced kernel for call features. These control kernels have no function profiles of their own.

| Panel | Kernel or total | Range | Pairs with fewer events |
|---|---|---|---|
| All 35 jobs | -7.125% | -7.230% to -7.019% | 7/7 |
| 21 outside reporting | -5.773% | -5.945% to -5.621% | 7/7 |
| Including userspace | -1.612% | -1.646% to -1.576% | 7/7 |

A configuration change also changes compiler output and layout. This comparison cannot attribute a difference to a single instruction or estimate a speedup on physical hardware.

### Development, storage and service jobs without function-entry tracing

On 7 new pairs against the matched no-tracing reference, median kernel cost changed by **-5.69%**. Including userspace, the change was **-0.61%**. 7 pairs used fewer kernel events.

The model started with the effects already observed in the traced configuration. It used that configuration’s fixed weights to transfer the differences observed on 35 earlier jobs. No function profiles came from the two control builds.

| Workload | Traced effect | Forecast | Kernel | Including userspace | Pairs lower |
|---|---|---|---|---|---|
| fio · Linux AIO | -5.33% | -5.70% | -5.23% | -0.61% | 7/7 |
| NGINX · new connections | -5.25% | -4.71% | -4.93% | -0.25% | 7/7 |
| Linux sample module builds | -6.18% | -6.05% | -5.98% | -0.76% | 7/7 |
| NGINX · keep-alive | -5.87% | -5.51% | -5.15% | -0.25% | 7/7 |
| Git repack and fsck | -6.39% | -6.54% | -5.97% | -0.59% | 7/7 |
| fio · io_uring | -4.36% | -4.87% | -4.43% | -0.53% | 6/7 |
| hackbench · threads | -5.74% | -5.48% | -5.48% | -0.28% | 7/7 |

Forecast error averaged 0.307 percentage points. Reusing the traced effect alone gave 0.301 points and predicting zero gave 5.309. The new observations entered the model after scoring. [Pair data](results/entry-apps/applications.json).

### Node Exporter without function-entry tracing

On 7 new pairs against the matched no-tracing reference, median kernel cost changed by **-13.17%**. Including userspace, the change was **-0.76%**. 7 pairs used fewer kernel events.

The model started with the effects already observed in the traced configuration. It used that configuration’s fixed weights to transfer the differences observed on 42 earlier jobs. No function profiles came from the two control builds.

| Workload | Traced effect | Forecast | Kernel | Including userspace | Pairs lower |
|---|---|---|---|---|---|
| All enabled collectors | -8.24% | -7.64% | -8.65% | -0.47% | 7/7 |
| Five system collectors | -14.90% | -14.53% | -13.60% | -0.72% | 7/7 |
| Network counters | -15.30% | -14.86% | -17.26% | -1.15% | 7/7 |

Forecast error averaged 1.447 percentage points. Reusing the traced effect alone gave 1.220 points and predicting zero gave 13.171. The new observations entered the model after scoring. [Pair data](results/entry-apps/exporter.json).

### PostgreSQL without function-entry tracing

On 7 new pairs against the matched no-tracing reference, median kernel cost changed by **-5.28%**. Including userspace, the change was **-0.71%**. 7 pairs used fewer kernel events.

The model started with the effects already observed in the traced configuration. It used that configuration’s fixed weights to transfer the differences observed on 45 earlier jobs. No function profiles came from the two control builds.

| Workload | Traced effect | Forecast | Kernel | Including userspace | Pairs lower |
|---|---|---|---|---|---|
| Logical backup and restore | -5.59% | -5.60% | -5.20% | -0.96% | 7/7 |
| Grouped SQL totals | -5.59% | -5.32% | -5.28% | -0.25% | 7/7 |
| PostgreSQL indexed reads | -5.96% | -5.71% | -5.05% | -0.60% | 7/7 |
| PostgreSQL durable updates | -6.62% | -6.45% | -5.35% | -0.65% | 7/7 |

Forecast error averaged 0.549 percentage points. Reusing the traced effect alone gave 0.723 points and predicting zero gave 5.220. The new observations entered the model after scoring. [Pair data](results/entry-apps/postgres.json).

## Where the change came from

The reporting group contains 14 statistics and utility jobs. The other group contains 21 jobs. Each contribution is a mean change in percentage points of the entire panel. The two contributions add to the mean cost change. The last column drops one entire pair at a time and recalculates the median for the group.

| Build | Group | Original share | Contribution | Median within group | Leave-one-pair-out range |
|---|---|---|---|---|---|
| stack | reporting | 30.84% | -1.439 pp | -4.646% | -4.664% to -4.643% |
| stack | other | 69.16% | -0.011 pp | -0.018% | -0.030% to -0.016% |
| stack | all | 100.00% | -1.450 pp | -1.439% | -1.442% to -1.436% |
| armstack | reporting | 33.14% | -1.948 pp | -5.847% | -5.883% to -5.845% |
| armstack | other | 66.86% | -0.180 pp | -0.036% | -0.517% to +0.142% |
| armstack | all | 100.00% | -2.127 pp | -1.965% | -2.281% to -1.862% |
| tuned | reporting | 30.83% | -3.162 pp | -10.287% | -10.292% to -10.264% |
| tuned | other | 69.17% | -4.151 pp | -5.905% | -5.998% to -5.904% |
| tuned | all | 100.00% | -7.313 pp | -7.259% | -7.314% to -7.258% |
| adapted | reporting | 30.84% | -3.312 pp | -10.730% | -10.745% to -10.723% |
| adapted | other | 69.16% | -4.100 pp | -5.894% | -5.906% to -5.888% |
| adapted | all | 100.00% | -7.412 pp | -7.387% | -7.405% to -7.380% |
| plainopt | reporting | 30.76% | -3.130 pp | -10.167% | -10.173% to -10.166% |
| plainopt | other | 69.24% | -4.001 pp | -5.773% | -5.793% to -5.759% |
| plainopt | all | 100.00% | -7.131 pp | -7.125% | -7.148% to -7.117% |
| broadstack | reporting | 31.73% | -1.393 pp | -4.383% | -4.389% to -4.381% |
| broadstack | other | 68.27% | -0.020 pp | -0.011% | -0.033% to -0.006% |
| broadstack | all | 100.00% | -1.413 pp | -1.412% | -1.422% to -1.406% |
| broadopt | reporting | 31.72% | -3.284 pp | -10.344% | -10.359% to -10.334% |
| broadopt | other | 68.28% | -4.186 pp | -6.135% | -6.181% to -6.087% |
| broadopt | all | 100.00% | -7.470 pp | -7.472% | -7.499% to -7.458% |

## Prediction accuracy

The unit is a percentage point of mean absolute error over the ten held-out jobs. Lower values are better. The no-change estimate is scored against the same outcomes. An early model uses the active probe jobs. The combination uses earlier training fits and the measured change in call rates.

| Build | Probes | Early or transferred | 25 jobs | No change |
|---|---|---|---|---|
| Network counter rows | 2 | 0.211 | 0.210 | 1.102 |
| Single-digit reports | 4 | 0.310 | 0.340 | 0.688 |
| Memory accounting | 1 | 0.150 | 0.156 | 0.280 |
| File mapping walk | 4 | 0.243 | 0.250 | 0.589 |
| Page release batches | 4 | 0.365 | 0.219 | 0.202 |
| Selected source changes | Transfer | 0.174 | — | 1.669 |
| Profile-guided compilation | 4 | 0.320 | 0.322 | 4.385 |
| Profile-guided inlining | 4 | 1.224 | 0.474 | 6.454 |
| Page lookup in map operations | 4 | 0.309 | 0.203 | 0.395 |
| Arm64 selected changes | 4 | 0.284 | 0.159 | 2.095 |
| Follow-up combination | Transfer | 0.609 | — | 7.403 |
| Refreshed compiler feedback | Transfer | 0.391 | — | 7.632 |
| No entry hooks · optimized | Transfer | 0.150 | 0.125 | 7.297 |
| Wider x86-64 with source changes | 4 | 0.161 | 0.209 | 1.543 |
| Wider x86-64 with source and compiler changes | 4 | 0.262 | 0.185 | 7.620 |
| One-byte separator and digit | 4 | 0.171 | 0.331 | 0.396 |
| Network reporting with paired stores | 4 | 1.216 | 1.124 | 1.430 |

For the combined build, including the network-to-decimal interaction gave 0.174 points of error. A simple sum of the independent forecasts gave 0.213 points. The fallback prediction of no change gave 1.669 points. The training and application selection favor reporting work, so these numbers should not be extrapolated to arbitrary systems.

## Cost of the first prediction

The active selector chose up to four jobs per change. The share compares measured kernel plus userspace events in the probe pair with a typical full 35-job pair. It excludes boot, setup, the no-op control, profiling and validation. All full runs still took place to score predictions and verify behavior.

| Build | Initial jobs | Pair share | Early error | No-change error |
|---|---|---|---|---|
| mib | snmp netstat | 2.22% | 0.211 pp | 1.102 pp |
| digits | memstat smaps procstat pidstat | 5.57% | 0.310 pp | 0.688 pp |
| smaps | smaps | 1.37% | 0.150 pp | 0.280 pp |
| filemap | netdev metadata fork grep | 2.45% | 0.243 pp | 0.589 pp |
| batch | netdev copy metadata fork | 2.76% | 0.365 pp | 0.202 pp |
| guided | netdev metadata disk copy | 2.93% | 0.320 pp | 4.385 pp |
| locality | netdev metadata disk copy | 2.92% | 1.224 pp | 6.454 pp |
| vmlookup | netdev snmp fork redis | 4.44% | 0.309 pp | 0.395 pp |
| armstack | memstat smaps snmp netstat | 4.59% | 0.284 pp | 2.095 pp |
| broadstack | memstat smaps snmp netstat | 4.76% | 0.161 pp | 1.543 pp |
| broadopt | netdev metadata memstat disk | 3.04% | 0.262 pp | 7.620 pp |
| pairwrite | netdev memstat smaps procstat | 4.15% | 0.171 pp | 0.396 pp |
| reportpair | smaps memstat netdev procstat | 4.15% | 1.216 pp | 1.430 pp |

## Reusing earlier changes

The history model matches compiled function size transitions observed in the original training traces. A replay is a retrospective calculation. A prior was saved before the performance counts of that revision. A zero estimate is used when no earlier build matches. This model is evaluated separately from the original combination and interaction model.

| Build | Stage | Matching earlier changes | Initial error | After probes | Probes alone |
|---|---|---|---|---|---|
| mib | replay | None | 1.102 pp | 0.211 pp | 0.211 pp |
| digits | replay | None | 0.688 pp | 0.310 pp | 0.310 pp |
| smaps | replay | None | 0.280 pp | 0.150 pp | 0.150 pp |
| filemap | replay | None | 0.589 pp | 0.243 pp | 0.243 pp |
| batch | replay | None | 0.202 pp | 0.365 pp | 0.365 pp |
| stack | replay | mib digits smaps | 0.228 pp | — | — |
| guided | prior | None | 4.385 pp | 0.320 pp | 0.320 pp |
| locality | prior | smaps stack guided | 2.831 pp | 0.957 pp | 1.224 pp |
| vmlookup | prior | None | 0.395 pp | 0.309 pp | 0.309 pp |
| tuned | prior | mib digits smaps stack guided locality | 0.499 pp | — | — |
| adapted | prior | guided locality tuned | 0.972 pp | — | — |
| pairwrite | prior | None | 0.396 pp | 0.171 pp | 0.171 pp |
| reportpair | prior | mib smaps stack pairwrite | 0.313 pp | 0.446 pp | 1.216 pp |

## Prometheus Node Exporter

The model saw the service’s baseline calls and instruction counts before making these forecasts. These three jobs are outside the main panel. Each result is the median over 7 fresh x86-64 pairs. The service and HTTP client run on the same guest. The all-events column includes both applications.

| Mode | Scrapes per run | Forecast | Kernel | All events | Kernel range |
|---|---|---|---|---|---|
| All enabled collectors | 8 | -1.63% | -3.43% | +0.11% | -4.39% to -1.78% |
| Five system collectors | 20 | -5.70% | -5.21% | -0.65% | -11.01% to -2.04% |
| Network counters | 40 | -8.52% | -9.83% | -0.52% | -16.20% to -3.66% |

The three forecast errors averaged 1.196 points. Predicting no change gave 6.155 points. Three scrape modes in one service provide limited evidence about other services.

## Further application tests for stack

Across 7 fresh pairs, the median aggregate kernel change was +0.05%. Including userspace it was +0.01%. These seven jobs had separate original-kernel profiles. All new measurements stayed out of the prediction model until after scoring.

| Job | Forecast | Kernel | All events | Kernel range | Fewer |
|---|---|---|---|---|---|
| fio · Linux AIO | 0.00% | -0.05% | -0.07% | -0.77% to +2.58% | 4/7 |
| NGINX · new connections | 0.00% | +0.43% | 0.00% | -0.66% to +0.69% | 2/7 |
| Linux sample module builds | 0.00% | +0.03% | 0.00% | -0.03% to +0.05% | 2/7 |
| NGINX · keep-alive | 0.00% | -0.20% | 0.00% | -1.08% to +0.54% | 5/7 |
| Git repack and fsck | 0.00% | +0.04% | -0.01% | -1.04% to +0.17% | 3/7 |
| fio · io_uring | 0.00% | +0.52% | +0.08% | -0.45% to +0.96% | 2/7 |
| hackbench · threads | 0.00% | -0.04% | +0.04% | -0.45% to +0.66% | 4/7 |

Mean prediction error was 0.187 percentage points. The zero-change reference gave 0.187. A difference in counts can reflect guest scheduling, asynchronous work and run order. See the checked outputs in [applications.csv](results/applications.csv).

## Node Exporter on locality

Before collecting changed-kernel data for these jobs, the model learned seven more application results. The table compares its first 35 labels with the updated 42-label model on the same three scrape modes. Each mode used 7 fresh pairs. The original x86-64 service traces were available to both fits.

| Collectors | First 35 | After apps | Kernel | All events | Kernel range | Fewer |
|---|---|---|---|---|---|---|
| All enabled collectors | -7.93% | -7.42% | -7.55% | -0.74% | -9.96% to -4.73% | 7/7 |
| Five system collectors | -6.34% | -6.01% | -3.06% | -0.13% | -11.75% to -2.23% | 7/7 |
| Network counters | -6.24% | -5.95% | -6.90% | -0.45% | -10.19% to -0.05% | 7/7 |

Mean absolute error changed from 1.437 to 1.345 percentage points. A zero prediction gave 5.839. The service labels entered the next fit only after scoring.

## Further application tests for locality

Across 7 fresh pairs, the median aggregate kernel change was -5.93%. Including userspace it was -0.65%. These seven jobs had separate original-kernel profiles. All new measurements stayed out of the prediction model until after scoring.

| Job | Forecast | Kernel | All events | Kernel range | Fewer |
|---|---|---|---|---|---|
| fio · Linux AIO | -6.25% | -5.00% | -0.60% | -12.00% to -4.22% | 7/7 |
| NGINX · new connections | -5.87% | -5.67% | -0.24% | -5.88% to -5.16% | 7/7 |
| Linux sample module builds | -5.87% | -6.19% | -0.79% | -6.23% to -6.13% | 7/7 |
| NGINX · keep-alive | -5.67% | -5.10% | -0.26% | -5.27% to -4.42% | 7/7 |
| Git repack and fsck | -7.28% | -6.42% | -0.63% | -6.55% to -5.10% | 7/7 |
| fio · io_uring | -6.34% | -4.57% | -0.56% | -11.03% to -2.73% | 7/7 |
| hackbench · threads | -6.07% | -5.90% | -0.35% | -6.13% to -5.34% | 7/7 |

Mean prediction error was 0.735 percentage points. The zero-change reference gave 5.549. A difference in counts can reflect guest scheduling, asynchronous work and run order. See the checked outputs in [applications.csv](results/applications.csv).

## Node Exporter on tuned

Before collecting changed-kernel data for these jobs, the model learned seven more application results. The table compares its first 35 labels with the updated 42-label model on the same three scrape modes. Each mode used 7 fresh pairs. The original x86-64 service traces were available to both fits.

| Collectors | First 35 | After apps | Kernel | All events | Kernel range | Fewer |
|---|---|---|---|---|---|---|
| All enabled collectors | -9.90% | -9.36% | -8.24% | -0.97% | -9.98% to -4.74% | 7/7 |
| Five system collectors | -11.79% | -11.61% | -14.90% | -0.38% | -17.55% to -10.59% | 7/7 |
| Network counters | -14.48% | -14.40% | -15.30% | -0.91% | -19.29% to -12.16% | 7/7 |

Mean absolute error changed from 1.863 to 1.772 percentage points. A zero prediction gave 12.813. The service labels entered the next fit only after scoring.

## Further application tests for tuned

Across 7 fresh pairs, the median aggregate kernel change was -5.99%. Including userspace it was -0.65%. These seven jobs had separate original-kernel profiles. All new measurements stayed out of the prediction model until after scoring.

| Job | Forecast | Kernel | All events | Kernel range | Fewer |
|---|---|---|---|---|---|
| fio · Linux AIO | -6.26% | -5.33% | -0.60% | -6.74% to -1.37% | 7/7 |
| NGINX · new connections | -6.05% | -5.25% | -0.23% | -5.52% to -4.64% | 7/7 |
| Linux sample module builds | -5.91% | -6.18% | -0.80% | -6.24% to -6.12% | 7/7 |
| NGINX · keep-alive | -5.73% | -5.87% | -0.27% | -6.22% to -5.15% | 7/7 |
| Git repack and fsck | -6.99% | -6.39% | -0.63% | -7.30% to -6.18% | 7/7 |
| fio · io_uring | -6.24% | -4.36% | -0.57% | -6.16% to -2.76% | 7/7 |
| hackbench · threads | -6.12% | -5.74% | -0.32% | -5.92% to -5.44% | 7/7 |

Mean prediction error was 0.714 percentage points. The zero-change reference gave 5.589. A difference in counts can reflect guest scheduling, asynchronous work and run order. See the checked outputs in [applications.csv](results/applications.csv).

## Node Exporter on adapted

Before collecting changed-kernel data for these jobs, the model learned seven more application results. The table compares its first 35 labels with the updated 42-label model on the same three scrape modes. Each mode used 7 fresh pairs. The original x86-64 service traces were available to both fits.

| Collectors | First 35 | After apps | Kernel | All events | Kernel range | Fewer |
|---|---|---|---|---|---|---|
| All enabled collectors | -10.15% | -9.49% | -8.44% | -0.37% | -10.53% to -4.78% | 7/7 |
| Five system collectors | -11.82% | -11.37% | -11.42% | -0.67% | -14.25% to -7.79% | 7/7 |
| Network counters | -14.52% | -14.17% | -17.31% | -1.12% | -22.44% to -14.20% | 7/7 |

Mean absolute error changed from 1.635 to 1.413 percentage points. A zero prediction gave 12.391. The service labels entered the next fit only after scoring.

## Further application tests for adapted

Across 7 fresh pairs, the median aggregate kernel change was -6.03%. Including userspace it was -0.66%. These seven jobs had separate original-kernel profiles. All new measurements stayed out of the prediction model until after scoring.

| Job | Forecast | Kernel | All events | Kernel range | Fewer |
|---|---|---|---|---|---|
| fio · Linux AIO | -6.48% | -5.33% | -0.64% | -6.99% to -0.57% | 7/7 |
| NGINX · new connections | -6.14% | -5.21% | -0.24% | -5.91% to -4.44% | 7/7 |
| Linux sample module builds | -5.92% | -6.14% | -0.78% | -6.29% to -6.09% | 7/7 |
| NGINX · keep-alive | -5.87% | -5.24% | -0.30% | -5.95% to -4.73% | 7/7 |
| Git repack and fsck | -6.90% | -6.41% | -0.65% | -6.59% to -6.17% | 7/7 |
| fio · io_uring | -6.44% | -5.84% | -0.69% | -10.25% to -4.88% | 7/7 |
| hackbench · threads | -5.98% | -5.66% | -0.30% | -6.07% to -4.89% | 7/7 |

Mean prediction error was 0.623 percentage points. The zero-change reference gave 5.689. A difference in counts can reflect guest scheduling, asynchronous work and run order. See the checked outputs in [applications.csv](results/applications.csv).

## PostgreSQL 17.12

Seven groups each booted five kernels. Each comparison below uses the same original kernel run within that group. The four estimates therefore share a control. Jobs used a local socket, ext4, synchronous commits, full page writes and fsync. The server ran as an unprivileged guest account. The setup and shutdown checks ran outside the job intervals.

The original image’s separate trace mapped 2,398 function names to 315 files. The model used this trace and three new baseline measurements to forecast all four jobs before running the modified kernels. The 35-label and 45-label fits use exactly the same prior for each build. Errors are mean absolute differences in percentage points. Each model learned the four new outcomes after scoring, bringing its total to 49.

| Build | Kernel | All events | Fewer | 35 labels | 45 labels | Zero forecast |
|---|---|---|---|---|---|---|
| stack | -0.17% | -0.024% | 5/7 | 0.299 | 0.299 | 0.299 |
| locality | -5.94% | -0.797% | 7/7 | 0.606 | 0.679 | 6.032 |
| tuned | -5.82% | -0.797% | 7/7 | 0.485 | 0.428 | 5.943 |
| adapted | -5.76% | -0.783% | 7/7 | 0.427 | 0.384 | 5.902 |

| Direct comparison | Kernel | All events | Kernel range | Fewer |
|---|---|---|---|---|
| tuned vs locality | -0.110% | -0.018% | -0.185% to +0.293% | 5/7 |
| tuned vs stack | -5.745% | -0.771% | -5.865% to -5.598% | 7/7 |
| adapted vs tuned | +0.130% | +0.011% | -0.290% to +0.366% | 2/7 |

| Build | Job | Forecast | Kernel | All events | Fewer |
|---|---|---|---|---|---|
| stack | PostgreSQL indexed reads | 0.00% | -0.31% | -0.021% | 6/7 |
| stack | PostgreSQL durable updates | 0.00% | -0.43% | -0.034% | 5/7 |
| stack | Grouped SQL totals | 0.00% | +0.44% | -0.003% | 2/7 |
| stack | Logical backup and restore | 0.00% | -0.02% | -0.028% | 5/7 |
| locality | PostgreSQL indexed reads | -5.42% | -6.18% | -0.747% | 7/7 |
| locality | PostgreSQL durable updates | -5.41% | -6.39% | -0.792% | 7/7 |
| locality | Grouped SQL totals | -5.72% | -5.98% | -0.353% | 7/7 |
| locality | Logical backup and restore | -4.86% | -5.58% | -1.016% | 7/7 |
| tuned | PostgreSQL indexed reads | -5.79% | -5.96% | -0.690% | 7/7 |
| tuned | PostgreSQL durable updates | -5.77% | -6.62% | -0.810% | 7/7 |
| tuned | Grouped SQL totals | -5.94% | -5.59% | -0.376% | 7/7 |
| tuned | Logical backup and restore | -5.26% | -5.59% | -1.051% | 7/7 |
| adapted | PostgreSQL indexed reads | -5.59% | -6.19% | -0.745% | 7/7 |
| adapted | PostgreSQL durable updates | -5.63% | -6.25% | -0.769% | 7/7 |
| adapted | Grouped SQL totals | -5.73% | -5.65% | -0.309% | 7/7 |
| adapted | Logical backup and restore | -5.27% | -5.51% | -1.008% | 7/7 |

Checks covered 512 prepared lookups, 64 committed updates, six passes over 101 aggregate rows and an ordered comparison of 16,384 rows after pg_dump and pg_restore. Counts include clients and validation. These small, cached runs do not estimate throughput, crash recovery or physical storage latency. See [per-job results](results/postgres.csv) and [raw matched counts](results/postgres-groups.csv).

## Git archives and database readback

Each filesystem used a fresh guest and a private disk snapshot. All 21 checks verified the same 346 kernel source files, a tar round trip and Git tree `55fbecfc0dfab11b972dffd79450dd7e199a6edb`. Writable volumes hosted Git and SQLite. After a read-only remount, the guest verified the packed Git objects, checksums, hard link data and both databases, including all 1,861 retained rows from the WAL run.

For the compressed read-only volumes the guest read the original files from the image, ran Git on the copied tree in temporary storage and compared the remounted filesystem with the unpacked archive. These jobs made no database writes.

| Build | Filesystem | Mode | Traced functions | Source files | Calls |
|---|---|---|---|---|---|
| base | ext4 | read/write | 375 | 26 | 724,001 |
| tuned | ext4 | read/write | 355 | 26 | 562,602 |
| adapted | ext4 | read/write | 355 | 26 | 562,285 |
| broadbase | ext4 | read/write | 385 | 27 | 797,714 |
| broadbase | xfs | read/write | 922 | 77 | 1,653,442 |
| broadbase | f2fs | read/write | 382 | 21 | 1,044,918 |
| broadbase | btrfs | read/write | 852 | 52 | 2,924,759 |
| broadbase | erofs | read-only | 75 | 12 | 54,093 |
| broadbase | squashfs | read-only | 45 | 14 | 141,515 |
| broadstack | ext4 | read/write | 385 | 27 | 797,618 |
| broadstack | xfs | read/write | 922 | 77 | 1,654,356 |
| broadstack | f2fs | read/write | 382 | 21 | 1,044,965 |
| broadstack | btrfs | read/write | 848 | 52 | 2,905,115 |
| broadstack | erofs | read-only | 75 | 12 | 54,093 |
| broadstack | squashfs | read-only | 45 | 14 | 141,514 |
| broadopt | ext4 | read/write | 365 | 27 | 633,395 |
| broadopt | xfs | read/write | 922 | 77 | 1,653,128 |
| broadopt | f2fs | read/write | 382 | 21 | 1,044,935 |
| broadopt | btrfs | read/write | 849 | 52 | 2,904,724 |
| broadopt | erofs | read-only | 76 | 12 | 54,097 |
| broadopt | squashfs | read-only | 45 | 14 | 141,514 |

The table includes calls assigned to the tested filesystem only. It excludes ambiguous names and dependencies. Counts come from a function profile and include setup and verification. The [volume log](results/filesystems.csv) and [source locations](results/filesystem-calls.csv) are separate from the timed comparisons.

Two earlier fixture runs stopped before a complete result. The [F2FS mount](rejected/f2fs-mount-01/README.md) needed a CRC32 checksum provider requested at run time. The [EROFS import](rejected/erofs-copy-01/README.md) needed a new working copy owned by its creator. Git retained its standard ownership check. Neither excluded run contributed a performance observation.

## Wider x86-64 driver configuration

The same three source edits changed kernel cost by -1.41% and combined cost by -0.33% over 7 pairs in the wider configuration. Both sides used the same module selection. The earlier guest model missed the held-out changes by 0.213 percentage points on average. The error after four local calibration jobs was 0.161.

### Why did the field names change?

An early cross-configuration comparison stopped when the ordered `/proc` fingerprint changed. Independent boots reproduced both original digests. The wider reference kept all 203 entries in order and added 9 entries. One new header groups 75 Multipath TCP counters. No entry was deleted or renamed.

| Virtual file | Added heading or counter | Kconfig selection | Linux source |
|---|---|---|---|
| /proc/net/netstat | MPTcpExt | CONFIG_MPTCP | [net/mptcp/mib.c · 114](notes/contracts/net/mptcp/mib.c) |
| /proc/meminfo | CmaTotal, CmaFree | CONFIG_CMA | [fs/proc/meminfo.c · 156](notes/contracts/fs/proc/meminfo.c) |
| /proc/vmstat | nr_zspages | CONFIG_ZSMALLOC | [mm/vmstat.c · 1204](notes/contracts/mm/vmstat.c) |
| /proc/vmstat | cma_alloc_success, cma_alloc_fail | CONFIG_CMA | [mm/vmstat.c · 1366](notes/contracts/mm/vmstat.c) |
| /proc/vmstat | balloon_inflate, balloon_deflate | CONFIG_MEMORY_BALLOON | [mm/vmstat.c · 1404](notes/contracts/mm/vmstat.c) |
| /proc/vmstat | balloon_migrate | CONFIG_BALLOON_COMPACTION | [mm/vmstat.c · 1407](notes/contracts/mm/vmstat.c) |

The [source-backed comparison](analysis/contracts/comparison.json) applies only to these two original configurations. The edited and optimized builds must reproduce the wide layout exactly. Every other workload check is still compared byte for byte. This contract was written after inspecting the configuration mismatch.

### Fresh training on this configuration

The instrumented guest linked built-in code only. The 25 training jobs recorded nonzero counters in 471 compilation units. A separate 35-job run reached 54,162 of 1,069,903 measurable lines (5.06%) in 940 files and 35,653 of 1,136,348 branch edges.

The wider coverage build compiled net/core/skbuff.o without counters because adding them prevented GCC from resolving a compile-time assertion. The network buffer code and assertion stayed in all kernels. The compiler used only the training recording. The larger panel includes setup and collection activity. Its line counts are separate from the six-panel union on the original configuration. [Wider build by file](results/broadcov/line-coverage.csv).

### How did the measurement configuration change?

The first diagnostic boot ran an optional device-tree startup test. One check required a PCI test device absent from the standard virtual machine. The guest emitted warnings and the run was rejected. The [boot records](rejected/broad-startup-01/README.md) describe the separate fixture checks. We excluded this startup test from all measured builds.

A separate Arm64 fixture ran the same kernel and PCI device with two board descriptions. The [generic run](rejected/broad-startup-01/arm64/generic.txt) had three failures. [Describing the device](rejected/broad-startup-01/arm64/described.txt) yielded 388 device-tree passes and zero failures. The [auxiliary checker](rejected/broad-startup-01/arm64/described-summary.txt) still flagged five missing messages and four unmatched start markers. These validation boots are outside the performance data.

A subsequent guest completed both coverage recordings. Its boot log also showed that IOMMU diagnostics were active. We kept this build as a control, then disabled the three optional diagnostic interfaces. Kconfig removed two dependent flags. Four compiled C objects disappeared. Both instrumented guests passed the same checks with the same userspace, firmware and QEMU. Only the final training recording supplied compiler feedback.

| Instrumented kernel | Files with hits | Lines reached | Measurable lines | Reached only here |
|---|---|---|---|---|
| broadpilot | 940 | 54,116 | 1,070,376 | 34 |
| broadcov | 940 | 54,162 | 1,069,903 | 80 |

The recordings shared 54,082 hit source lines. They are single observations under different configurations. Scheduling, boot activity and measurement overhead can shift line counts. They cannot establish a performance change. [Review the configuration and input changes](results/broadcov/diagnostics.json).

### Isolating the compiler contribution

Each of 7 groups ran the original, the three source edits alone, and those edits with compiler feedback. All 6,800 modules matched byte for byte between the two edited builds. The linked kernels shared a dependency graph. The build verified 18,508 unchanged objects outside the target list and recorded 2 regenerated boot objects.

GCC confirmed profile use in 460 objects covering 7,051 functions. It used ordinary settings for 5 fallback objects. We withheld 6 profiles. The earlier inlining policy applied to 46 active files.

The optimized debug index names one more generated header. We regenerated it from the original Linux sources and verified its bytes. The same header already existed in the ordinary build directory. [Why the check initially stopped](METHODS.md#when-a-generated-header-appears-in-only-one-debug-index)

| Comparison | Kernel | Pairs lower | With userspace | Ten held-out jobs | Jobs over +2% |
|---|---|---|---|---|---|
| Edits vs original | -1.429% | 7/7 | -0.338% | -1.551% | None |
| Compiler on top of edits | -6.129% | 7/7 | -1.415% | -6.119% | None |
| Both vs original | -7.472% | 7/7 | -1.749% | -7.589% | None |

The original combined model missed the ten held-out changes by 0.278 percentage points on average, compared with 0.262 after four local probes and 7.620 for no change. These are familiar jobs on a different configuration. The individual medians need not add to the combined effect.

Review the [target list](models/broadopt/wide-plan.json), [compiler evidence](results/broadopt/compiler.json) and [same-group measurements](results/broadopt/source-comparison.json).

### Development, storage and service jobs on the wider configuration

Across 7 additional matched pairs the kernel cost changed by **-6.15%** and the total including userspace by **-0.67%**. The model used 35 previous local observations. These jobs supplied no compiler feedback.

| Workload | Original effect | Forecast | Kernel | Including userspace | Pairs lower |
|---|---|---|---|---|---|
| fio · Linux AIO | -5.33% | -5.66% | -5.04% | -0.62% | 7/7 |
| NGINX · new connections | -5.25% | -5.44% | -5.58% | -0.31% | 7/7 |
| Linux sample module builds | -6.18% | -6.52% | -6.40% | -0.83% | 7/7 |
| NGINX · keep-alive | -5.87% | -6.15% | -5.65% | -0.25% | 7/7 |
| Git repack and fsck | -6.39% | -6.34% | -6.46% | -0.64% | 7/7 |
| fio · io_uring | -4.36% | -4.59% | -5.72% | -0.67% | 7/7 |
| hackbench · threads | -5.74% | -5.73% | -5.68% | -0.40% | 7/7 |

Forecast error averaged 0.383 percentage points, compared with 0.365 for copying the earlier effect and 5.789 for zero. [Results and trial identities](results/wide-apps/applications.json).

### Node Exporter on the wider configuration

Across 7 additional matched pairs the kernel cost changed by **-11.32%** and the total including userspace by **-0.82%**. The model used 42 previous local observations. These jobs supplied no compiler feedback.

| Workload | Original effect | Forecast | Kernel | Including userspace | Pairs lower |
|---|---|---|---|---|---|
| All enabled collectors | -8.24% | -8.46% | -7.22% | -0.73% | 7/7 |
| Five system collectors | -14.90% | -14.31% | -13.31% | -0.83% | 7/7 |
| Network counters | -15.30% | -14.29% | -14.00% | -0.86% | 7/7 |

Forecast error averaged 0.845 percentage points, compared with 1.304 for copying the earlier effect and 11.509 for zero. [Results and trial identities](results/wide-apps/exporter.json).

### PostgreSQL on the wider configuration

Across 7 additional matched pairs the kernel cost changed by **-5.68%** and the total including userspace by **-0.76%**. The model used 45 previous local observations. These jobs supplied no compiler feedback.

| Workload | Original effect | Forecast | Kernel | Including userspace | Pairs lower |
|---|---|---|---|---|---|
| Logical backup and restore | -5.59% | -5.77% | -5.48% | -1.02% | 7/7 |
| Grouped SQL totals | -5.59% | -5.72% | -6.40% | -0.36% | 7/7 |
| PostgreSQL indexed reads | -5.96% | -6.03% | -5.70% | -0.66% | 7/7 |
| PostgreSQL durable updates | -6.62% | -6.70% | -6.06% | -0.73% | 7/7 |

Forecast error averaged 0.484 percentage points, compared with 0.436 for copying the earlier effect and 5.911 for zero. [Results and trial identities](results/wide-apps/postgres.json).

## Native CPU cost of formatting guest counters

The two guests supplied 3,328 unsigned counter values. The first 12 training mixes fixed a prediction for each later replay. On the 28 reserved mixes, the earlier single-digit edit changed CPU cost by **-31.33%**. Writing the delimiter and digit together changed it by **-42.26%**. The median absolute difference between the two original copies was 5.00%.

This table measures an extracted C function on one x86-64 machine. It excludes the rest of procfs, the old network formatting calls, VM overhead, and service latency. The subsets overlap. Negative values mean less thread CPU time.

| Input mix | Fields | Digit edit | Paired store | Paired vs digit | Control, absolute |
|---|---|---|---|---|---|
| All reserved samples | 2539 | -31.33% | -42.26% | -16.25% | 5.00% |
| All recorded guest values | 3328 | -29.73% | -38.92% | -14.42% | 4.10% |
| Original configuration | 1648 | -28.14% | -37.52% | -14.29% | 5.86% |
| Wider configuration | 1680 | -29.84% | -41.24% | -15.25% | 6.80% |
| After Redis, HTTP and UDP | 832 | -29.56% | -37.33% | -11.94% | 6.69% |
| Reserved, excluding network reports | 1097 | -21.93% | -28.38% | -9.11% | 6.29% |
| Memory values with padding | 288 | -1.85% | -4.81% | -2.06% | 6.21% |
| CPU and softirq | 248 | -23.63% | -30.55% | -7.27% | 5.53% |
| VM counters | 1200 | -31.91% | -42.65% | -13.81% | 7.99% |
| Selected SNMP counters | 400 | -34.12% | -47.62% | -21.21% | 6.58% |
| Extended TCP and IP | 1192 | -42.75% | -57.58% | -24.23% | 4.63% |

### Did the native model transfer?

The table shows mean absolute error in percentage points. Each reserved mix counts once. The training mean predicts a single average for each edit. The final update uses all 40 guest mixes after scoring.

| Version | Learned forecast | Training mean | Zero change |
|---|---|---|---|
| Earlier digit edit | 4.97 | 12.57 | 29.72 |
| Paired store | 4.56 | 15.80 | 38.05 |

For the wider guest's padded memory counters after network activity, 0 of 37 fields qualified for the paired store. The model predicted -5.39% and the measured change was -8.69%.

For the wider guest's extended network counters after network activity, 139 of 149 fields qualified for the paired store. The model predicted -46.57% and the measured change was -55.19%.

[Field selection and measurement protocol](METHODS.md#timing-the-decimal-formatter) · [Frozen forecasts](models/counter-native/predictions.json) · [Samples](results/formatter-samples.csv) · [Every timing](results/formatter-periods.csv) · [Post-test model](models/counter-native/after.json) · [Candidate patch](review/linux-6.12.123-pairwrite.patch)

## Native cost of combining the two reporting edits

The combined routine retains the paired write for a one-byte delimiter and an unpadded single digit. It adds the general digit path for other small values. We replayed values from the earlier guests with two different placements of the C functions on the x86-64 CPU. We checked the formatted bytes on every series.

The combined edit **missed** the native timing threshold for replacing the paired write. It needed a lower median cost in both layouts and savings greater than 4.82%. The threshold uses the larger of 1% and the median absolute difference between two copies of the paired write. This is a check on the isolated helper. It cannot establish a change in the speed of an application or of the kernel.

For each sweep, we estimated the CPU time needed to replay the 2,539 fields in the 28 reserved samples once. The first comparison uses the average time of the two copies as its denominator. Negative values mean less CPU time.

| Comparison | Median | Forward layout | Reverse layout | Lower |
|---|---|---|---|---|
| Combined vs paired write | +1.293% | +3.763% | -0.084% | 6/16 |
| Combined vs digit edit | -11.834% | -11.047% | -13.117% | 15/16 |
| Duplicate vs paired write | -2.536% | -1.709% | -3.491% | 12/16 |

The model chose `base/files/snmp` for the first timing using the field counts in the training set. Each forecast was saved before timing the next set. The errors below give equal weight to each reserved sample. Only the combined routine was new. We had measured the parent edits on these distributions before.

| Forecast relative to paired write | Mean absolute error |
|---|---|
| No change | 3.713 pp |
| Source paths | 3.187 pp |
| One sample | 3.154 pp |
| Twelve samples | 3.456 pp |

After scoring, the model updated on 40 guest samples. Four artificial controls stayed out. [All samples and predictions](results/host-mix-cases.csv) · [Sweep totals](results/host-mix-sweeps.csv) · [Protocol](models/host-mix/plan.json)

## How much did the new formatter change a running kernel?

Five x86-64 kernels ran the same 35 jobs in each of seven groups. Two changed only the decimal helper. Two also changed the network and mapping reports. A fifth kept the release source intact. Each group used fresh guests and identical inputs.

Replacing the first digit edit in the three-file patch changed the combined kernel instruction count by **+0.101%**. The seven changes ranged from -0.107% to +0.278%. Including userspace, the change was **+0.022%**. These are emulated instruction counts. The native helper timings above cover much less work.

The first two comparisons use the release as reference. The third and fourth replace the first digit edit with the paired write. Parentheses count groups with lower kernel cost. The interaction subtracts the standalone replacement from the replacement in the three-file patch using the same release denominator for both. A negative value means greater savings in combination.

| Group | Paired write vs release | Three edits vs release | Replacement alone | Replacement with other edits | Interaction, pp |
|---|---|---|---|---|---|
| All 35 jobs | -0.177% (7/7) | -1.344% (7/7) | +0.149% (2/7) | +0.101% (2/7) | -0.018 |
| Monitoring | -0.601% (7/7) | -8.741% (7/7) | +0.588% (0/7) | +0.531% (0/7) | -0.111 |
| Utilities | -0.753% (7/7) | -2.073% (7/7) | +0.288% (0/7) | +0.334% (0/7) | -0.023 |
| Outside monitoring and utilities | +0.025% (2/7) | -0.031% (4/7) | +0.056% (3/7) | -0.003% (5/7) | +0.016 |
| Ten reserved jobs | -0.420% (7/7) | -1.457% (7/7) | +0.198% (0/7) | +0.204% (0/7) | +0.036 |

### Did the first workload improve the forecasts?

Earlier traces split formatting calls into calls through the wrapper and calls made directly. Using 25 training workloads, the model chose **Extended TCP and IP counters** (`netstat`) for a single paired check. It predicted -1.185% and observed -3.869% in that check. The probe used 169,903,877 instructions across the two measured intervals (0.152% of the later seven complete pairs for those two kernels). This ratio excludes boot, tracing, compilation, earlier trials and the other three kernels.

The agreement check skipped 2 other jobs because leaving out one training case at a time gave opposing updates. The comparison uses mean absolute error in percentage points. Every job gets equal weight, including jobs where neither helper ran.

| Forecast | Ten reserved jobs | All 34 jobs outside the probe |
|---|---|---|
| Zero change | 0.3488 | 0.2631 |
| Two call rates | 0.1981 | 0.1448 |
| One test | 0.2059 | 0.1521 |
| One test with agreement check | 0.2052 | 0.1535 |

The six largest absolute changes in the replacement comparison appear below. Selection by observed magnitude makes this table descriptive. All workloads appear in the download.

| Workload | Split | Before test | With agreement check | Observed | Lower cost | Including userspace |
|---|---|---|---|---|---|---|
| Process mapping reports | train | +3.448% | +3.490% | +3.071% | 0/7 | +1.182% |
| Combined metrics scrape | holdout | +2.369% | +2.369% | +2.145% | 0/7 | +0.832% |
| Extended TCP and IP counters | train | -1.185% | -1.353% | -1.278% | 7/7 | -0.242% |
| Memory and VM counters | train | -0.070% | -0.072% | -0.505% | 7/7 | -0.152% |
| net-tools protocol report | holdout | -0.091% | -0.104% | -0.411% | 5/7 | -0.260% |
| Disk usage and allocation | holdout | +0.000% | +0.000% | -0.248% | 5/7 | -0.203% |

After scoring, the model refit both coefficients on 60 observations. The locked predictions remain separate from that update.

[Study design](METHODS.md#transferring-the-edit-between-kernel-contexts) · [Locked forecasts](models/formatter-transfer/forecast.json) · [Per-job results](results/formatter-kernel-jobs.csv) · [All five raw counts per group](results/formatter-kernel-blocks.csv) · [Post-test model](models/formatter-transfer/updated.json) · [Combined patch](review/linux-6.12.123-reportpair.patch)

### Which changed functions should guide testing?

The decimal edit also changed the size of a hexadecimal routine in the same C file. The compiler assigned a different entry line to that routine even though its definition stayed byte-identical. We tested both possible sets of features against the same later seven pairs of release and patched kernels.

| Routine | C definition | Binary bytes | Compiler entry line |
|---|---|---|---|
| `seq_put_decimal_ull_width` | Edited | 259 → 296 | 693 → 693 |
| `seq_put_hex_ll` | Unchanged | 335 → 303 | 744 → 754 |

| Rule for choosing four tests | Selected workloads | Instructions in both guests |
|---|---|---|
| Both resized functions | netdev, memstat, smaps, procstat | 666,312,308 |
| Edited definition only | memstat, smaps, procstat, pidstat | 894,065,428 |

Both fits used each set of four measurements. Comparing fits down a column of estimates with the same test set isolates the change in features. Comparing different test sets includes measurement variation. The instruction totals exclude the control interval and guest startup. Lower mean absolute error is better.

| Model features | Selection rule | Ten reserved jobs, pp | All 30 jobs outside both sets, pp |
|---|---|---|---|
| Both resized functions | Both resized functions | 0.22943 | 0.17151 |
| Both resized functions | Edited definition only | 0.54689 | 0.28107 |
| Edited definition only | Both resized functions | 0.21317 | 0.15476 |
| Edited definition only | Edited definition only | 0.38165 | 0.23595 |
| Zero change | None | 0.31870 | 0.20190 |

The same function can compile differently without a textual edit. A comparison on this one change cannot determine a general rule for filtering such functions.

[Original plan](models/entry-scope/plan.json) · [Both selections](models/entry-scope/design.json) · [Frozen weights](models/entry-scope/forecast.json) · [Workload costs](results/entry-scope.csv)

## Did the formatter model transfer to Node Exporter?

A real Prometheus Node Exporter answered HTTP requests within each guest. One mode collected network counters 40 times. Another requested five system collectors 20 times. A third requested all enabled collectors eight times. Each request checked HTTP status, metric names and the required collectors. The source changes and the collector modes form six combinations. Every kernel uses the same configuration.

The model selected **Five system collectors** (with network and mapping edits). The first two measured intervals cost 2,113,653,978 instructions. That is 2.350% of all 28 confirmation guests' workload intervals, excluding boot, earlier training, reference runs and profiles. This is a ratio of recorded events, not a timing estimate.

For that test the model predicted -0.134% and observed +2.633%. The confirmation results below use seven fresh groups. Negative percentages mean lower cost for the paired write. The reference has the earlier digit edit in each row.

| Source context | Scrape | Before test | After agreement check | Kernel | With userspace | Groups lower |
|---|---|---|---|---|---|---|
| Formatter alone | Network counters | +0.000% | +0.000% | +0.419% | +0.053% | 2/7 |
| Formatter alone | Five system collectors | -0.028% | -0.028% | -3.948% | +0.053% | 4/7 |
| Formatter alone | All enabled collectors | -0.015% | -0.015% | +0.588% | -0.152% | 1/7 |
| With network and mapping edits | Network counters | -0.173% | -0.173% | -1.752% | -0.042% | 5/7 |
| With network and mapping edits | Five system collectors (first test) | -0.134% | -0.134% | +0.275% | +0.131% | 3/7 |
| With network and mapping edits | All enabled collectors | -0.044% | -0.044% | -0.229% | +0.395% | 4/7 |

The primary score covers the five untested combinations. The second score also removes the same collector mode under the other source context. Both are mean absolute errors in percentage points. The few jobs share software, so small differences may reverse on another workload.

| Model | Five untested combinations | Four different-mode combinations |
|---|---|---|
| No change | 1.3869 | 0.7467 |
| 25 training observations | 1.3338 | 0.6889 |
| 60 observations | 1.3409 | 0.6962 |
| One new paired scrape | 1.3409 | 0.6962 |
| Paired scrape with agreement check | 1.3409 | 0.6962 |

After evaluation the model refit on 66 observations. It did not count the first paired test as another training example. [Methods](METHODS.md#transferring-the-formatter-to-node-exporter) · [Forecast](models/collector-transfer/forecast.json) · [Predictions and results](results/collector-forecasts.csv) · [All paired counts](results/collector-counts.csv) · [Updated coefficients](models/collector-transfer/updated.json)

## Changing one loadable driver

The zram driver detects pages containing one repeated word. [The patch](patches/zpages.patch) groups four adjacent comparisons in a loop. The first and last words still provide a quick rejection. The original and changed classifiers both passed 248,180 checks covering five page sizes and two word widths.

The original and edited modules ran with **the same boot image and debug ELF**. The zram module changed. The other 6,799 modules were byte-identical. Identify the module itself to distinguish these two source contexts. KUnit ran on the shared kernel and provides no direct test of this module.

Six file and database images gave a median change of **-0.805%** in kernel instructions for direct writes across 7 matched pairs. The range was -0.806% to -0.805%. Excluding the mostly empty Ext4 volume gave -0.290%. All input pages were read back and compared byte for byte.

| Workload set | Write, kernel | Write, total | Read, kernel | Write pairs lower |
|---|---|---|---|---|
| All six real images | -0.805% | -0.805% | -0.004% | 7/7 |
| Exclude Ext4 | -0.290% | -0.290% | -0.002% | 7/7 |
| Only images without uniform pages | +0.001% | +0.001% | -0.003% | 1/7 |
| Synthetic controls | -0.449% | -0.449% | +0.022% | 7/7 |

| Input | Compressor | Uniform pages | Forecast | Kernel writes | Kernel reads |
|---|---|---|---|---|---|
| Compressed CramFS archive | zstd | 0 / 115 | +0.001% | +0.002% | -0.324% |
| Compressed EROFS archive | 842 | 0 / 420 | 0.000% | 0.000% | -0.001% |
| Ext4 source volume | lz4 | 3,721 / 4,096 | -10.667% | -10.662% | +0.002% |
| Kernel source archive | lz4hc | 0 / 312 | 0.000% | 0.000% | +0.001% |
| Overwrite after a bulk deletion | lzo | 1,941 / 2,720 | -3.110% | -3.108% | +0.001% |
| SQLite release catalog | lzo | 0 / 2,720 | +0.001% | +0.001% | 0.000% |
| One different word per page | deflate | 0 / 512 | -0.090% | -0.094% | +0.009% |
| Uniform nonzero pages | lz4hc | 1,024 / 1,024 | -29.705% | -29.668% | +0.002% |

The initial SQLite catalog held 86,682 regular Linux release files. The second write overwrote that zram device with a same-size database after deleting all but 21,670 rows. The Ext4 image was mounted read-only in the guest and 96 file hashes were checked. The two final rows are controls and stay out of the real-image estimate.

Four generated probes supplied three paired observations each. The linear model estimated changes in write cost from the original count, page count, last-word matches and the number of loop iterations removed. Before learning the six file and database labels it missed by 0.001 percentage points on average. Assuming no change missed by 2.296 points. The updated fit includes all 12 inputs, including both controls.

The counts cover direct 64 KiB transfers with a shorter final request when necessary. Initialization, readback checking and mounting lie outside those intervals. The profile boots ran separately. Sparse storage can give a different result from dense application data. No application runtime or memory gain follows directly from this measurement.

[Raw pairs](results/zpages/matched.csv) · [Original and changed module IDs](results/zpages/identity.json) · [Function traces](results/zpages/traces.json) · [Frozen forecasts](models/zpages/transfer.json) · [Scored observations](results/zpages/evaluation.json)

### What reaches a mounted filesystem?

Five jobs ran on a journaled Ext4 filesystem backed by zram. Across 7 fresh groups the median change was **-0.498% in kernel instructions** and -0.215% with userspace included. Excluding the full image copy left -0.186% in the kernel.

Each group used three boots. A second copy of the original driver measured ordinary run-to-run changes against the same reference. The last column shows the median absolute change in that comparison. A small result close to the control is inconclusive.

| Application operation | Four-pattern forecast | After direct transfers | Kernel | With userspace | Kernel lower | Original vs original |
|---|---|---|---|---|---|---|
| Write full Ext4 image | -3.504% | -3.508% | -3.509% | -3.452% | 7/7 | 0.126% |
| Preserve zero blocks as holes | 0.000% | 0.000% | +0.056% | +0.052% | 1/7 | 0.059% |
| Restore SQLite catalog | +0.001% | +0.001% | +0.013% | +0.013% | 2/7 | 0.106% |
| Delete three quarters of catalog | -0.500% | -0.500% | -0.502% | -0.206% | 7/7 | 0.025% |
| Commit and repack Git tree | — | — | -0.107% | -0.031% | 5/7 | 0.271% |
| All five | — | — | -0.498% | -0.215% | 7/7 | 0.044% |
| Exclude full image copy | — | — | -0.186% | -0.088% | 7/7 | 0.129% |

The two copies produced the same file after a read-only remount. One submitted 4,096 data blocks. The other skipped all-zero blocks and submitted 375. Treat the difference between copy methods separately from the change of driver. SQLite committed a real deletion. The guest checked every retained row, the index query and database integrity. Git repacked its objects and passed a full integrity check after remount.

The four generated patterns gave 0.019 percentage points of mean absolute error across four file operations. Learning from all twelve direct transfers gave 0.017 points, versus 1.020 for no change. This tests transfer to new operations on reused input data. Only the original driver provided the application baselines. The model withheld a Git forecast because its generated object files were unknown. The final fit contains 16 labels.

[All mounted observations](results/zpages/mounted.csv) · [Forecasts](models/zpages/mounted-predictions.json) · [Traces and results](results/zpages/mounted.json) · [Updated model](models/zpages/mounted-after.json) · [Application commands](guest/zdrive-job.sh)

### Extracted function on the build host

This is a separate userspace C measurement of the two page classifiers. It excludes the driver, compression and kernel I/O. Negative changes mean less thread CPU time. Equal-code controls repeat the original function twice under the same scheduling and memory conditions.

| Host condition | All six | Exclude Ext4 | No uniform pages | Faster pairs | Median absolute equal-code change | Error vs no change (ns/page) |
|---|---|---|---|---|---|---|
| [No concurrent lab jobs](results/zpages/native.json) | -20.98% | -19.99% | +0.89% | 16/16 | 6.12% | 2.70 / 14.85 |
| [During kernel builds](results/zpages/native-during-build.json) | -27.21% | -15.50% | -1.33% | 15/16 | 14.29% | 2.62 / 31.86 |

Each comparison combines eight rounds in each of two opposite link orders. The last column scores a separate linear fit on four generated patterns, frozen before collecting the six real observations. Small changes near the equal-code variation are inconclusive. Treat the full-driver comparison above as the kernel result. The isolated CPU figures cannot predict application latency.

[C harness](tests/zram-host.c) · [Timing protocol](tools/native_pages.py) · [Host predictions](models/zpages/native-predictions.json) · [Final host fit](models/zpages/native-after.json)

## Do the kernel and driver changes work together?

Running the optimized image with the edited zram driver changed kernel instructions by **-3.583%** over all five mounted operations. Including userspace gave -1.596%. The kernel count was lower in 7 of 7 groups.

Each group boots all four combinations. The original pair is `broadbase`. `broadopt` changes the built-in image, `zpages` changes the driver, and `joint` combines them. All four run the same commands and read-only remount checks. The two optimized kernels match byte for byte. The two versions with the edited driver share all module hashes.

The driver-on-optimized column isolates the extra contribution of changing the driver on the optimized kernel. Interaction is the difference in cost from adding both individual changes, in percentage points of the original count. Positive means more expensive than that prediction. The calculation uses each matched group separately.

| Job | Image alone | Driver alone | Forecast together | Together | With userspace | Driver on optimized | Interaction (pp) |
|---|---|---|---|---|---|---|---|
| Write full Ext4 image | -4.618% | -4.359% | -7.351% | -7.893% | -7.764% | -3.655% | +0.859 |
| Preserve zero blocks as holes | -2.237% | -0.054% | -2.159% | -2.201% | -2.039% | -0.003% | +0.052 |
| Restore SQLite catalog | -1.111% | -0.002% | -1.009% | -1.178% | -1.172% | -0.068% | -0.138 |
| Delete three quarters of catalog | -2.364% | -0.543% | -2.874% | -2.895% | -1.346% | -0.547% | -0.026 |
| Commit and repack Git tree | -4.736% | +0.184% | — | -4.733% | -1.372% | +0.031% | +0.033 |
| All five jobs | -3.145% | -0.453% | — | -3.583% | -1.596% | -0.506% | +0.015 |
| Excluding full image copy | -3.011% | -0.157% | — | -3.227% | -1.367% | -0.182% | -0.073 |

The held-back condition was the combination. The data and job names were known. Fourteen earlier boots measured the kernel-only effect. We then froze every forecast before launching 28 fresh measurement guests. Four separate tracing boots stayed outside the estimates.

The model trained on 16 earlier driver observations had 0.193 percentage points of mean absolute error on four jobs. Copying the earlier measured driver saving gave 0.206 points. Predicting only the kernel effect gave 1.197 points. Predicting no change gave 3.542 points. Git remained unscored. The next fit adds four observations of the driver on the optimized kernel and now contains 20 labels.

[Matched groups](results/joint/counts.csv) · [Forecast](models/joint/forecast.json) · [Updated fit](models/joint/after.json) · [Binary comparison](results/joint/composition.json) · [Full measurements](results/joint/observed.json)

## Running loadable modules

In a separate guest for each wide build, we loaded 6 modules. Each guest verified 96 source files (1,255,910 bytes) on CramFS, copied them to Minix, archived them on BFS and checked the restored files. All block devices lived in RAM. Each guest also configured 32 dummy interfaces, checked 24 network snapshots and unloaded every module.

The counts below come from a separate function profile between load and unload. They include only names with one source location among the running kernel and these modules. A zero means no unambiguous hits. The MTD module supplies a CramFS dependency. The fixture uses block devices.

| Build | Module | Traced functions | Calls |
|---|---|---|---|
| broadbase | fs/bfs/bfs.ko | 17 | 6,131 |
| broadbase | drivers/block/brd.ko | 2 | 14,827 |
| broadbase | fs/cramfs/cramfs.ko | 12 | 6,843 |
| broadbase | drivers/net/dummy.ko | 3 | 960 |
| broadbase | fs/minix/minix.ko | 30 | 10,004 |
| broadbase | drivers/mtd/mtd.ko | 1 | 1 |
| broadstack | fs/bfs/bfs.ko | 17 | 6,131 |
| broadstack | drivers/block/brd.ko | 2 | 14,827 |
| broadstack | fs/cramfs/cramfs.ko | 12 | 6,843 |
| broadstack | drivers/net/dummy.ko | 3 | 928 |
| broadstack | fs/minix/minix.ko | 30 | 10,004 |
| broadstack | drivers/mtd/mtd.ko | 1 | 1 |
| broadopt | fs/bfs/bfs.ko | 18 | 6,133 |
| broadopt | drivers/block/brd.ko | 2 | 14,827 |
| broadopt | fs/cramfs/cramfs.ko | 12 | 6,843 |
| broadopt | drivers/net/dummy.ko | 3 | 956 |
| broadopt | fs/minix/minix.ko | 30 | 10,004 |
| broadopt | drivers/mtd/mtd.ko | 1 | 1 |

[Per-function calls and source lines](results/module-traces.csv). These boots supplied no instruction counts.

## What did a single new test contribute?

The selector uses earlier responses for the same source edits. For each job, it gives more weight to builds with matching function sizes before and after the edits. A single new measurement can then adjust that estimate. The comparison uses the same ten reserved jobs and previously unseen target measurements. All errors below are mean absolute errors in percentage points.

| Build | Selected job | Zero | Original x86 | Equal weights | Binary weights | One job | Usual probes |
|---|---|---|---|---|---|---|---|
| broadopt | fork | 7.620 | 0.278 | 0.315 | 0.311 | 0.325 | 0.262 |

**broadopt** used 111,721,297 kernel and user events in its single probe pair, 22.9% of the 487,924,784 events in the 4 usual jobs. Applying the one-job correction changed error by +0.014 points relative to binary weights alone. [Selection and weights](models/broadopt/one-test/design.json) · [Predictions before the full test](models/broadopt/one-test/forecast.json) · [Actuals](results/broadopt/one-test.json)

Each strategy uses two new boots. Counts exclude boot, preparation and the no-op controls. Earlier builds had already run these jobs. A small prediction error cannot establish that an unexecuted job returns the correct output.

## Arm64 transfer

The identical patch produced a median of -1.97% kernel events relative to the original Arm64 image. The all-events change was -0.39%. The uncalibrated x86-64 prior missed by 0.550 percentage points, compared with 0.284 after Arm64 calibration.

This tests a second instruction set, CPU model and kernel configuration on familiar workloads. Of the 37 cross-platform checks, only the hashes of the compiled utilities and the configuration-dependent list of procfs fields differed. Every test uses its own architecture’s reference output. Raw counts are compared within an architecture.

## Measured reach

On the instrumented x86-64 build, 69,899 of 1,071,262 measurable source lines (6.52%) and 39,221 of 1,012,620 compiler branch edges recorded an event. At least one line was hit in 919 files. These denominators include only instrumented compilation units. The data include collection activity.

## Device workloads and startup

The virtual PC transferred an archive of 346 source files and a 2 MiB payload through SATA and Virtio SCSI on ext4, then through USB storage on FAT32. Each volume was unmounted and remounted read-only for comparison. Two Ethernet adapters on a private emulated hub transferred 4 MiB over HTTP between guest network namespaces.

The application panel, device jobs and a separate startup and setup recording reached **185,689 distinct lines** in 2,390 files. That is 17.33% of measurable lines in this instrumented configuration. The device tests passed on 17 x86-64 performance images. The device and startup counts were collected separately from compiler training.

| Scope | Main | New on devices | Further startup | Union | Measurable |
|---|---|---|---|---|---|
| All | 69,899 | 34,354 | 81,436 | 185,689 | 1,071,262 |
| Drivers | 1,707 | 4,477 | 39,049 | 45,233 | 411,563 |

The startup recording includes guest preparation, a no-op control and coverage collection. New lines are counted in table order using the source path and line number on the exact same image. [Compare source areas](results/source-reach.csv) or [inspect checks](results/device-checks.csv).

## Coverage across 6 recordings

All recordings used one x86-64 coverage image. Together they reached 2,425 of 4,131 instrumented release paths. The first three columns of new hits use the same order as the device table. Each later column counts newly visited entries only.

| Metric | Main | Devices | Startup | Exporter | Other apps | PostgreSQL | Total | Eligible | Share |
|---|---|---|---|---|---|---|---|---|---|
| Source lines | 69,899 | 34,354 | 81,436 | 1,241 | 5,170 | 688 | 192,788 | 1,071,262 | 18.00% |
| Branch edges | 39,221 | 18,370 | 37,686 | 669 | 3,147 | 527 | 99,620 | 1,012,620 | 9.84% |
| Function instances | 7,114 | 3,447 | 8,208 | 195 | 555 | 69 | 19,588 | 95,931 | 20.42% |

A source line counts once by path and line number. Function instances and branches count separately in each compiler unit, including multiple instantiations of one inline function. The analysis checks ordered branch and block identifiers before combining hits. Coverage includes some collection activity and excludes files and paths that GCC did not instrument. [Subsystem totals](results/exposure/subsystems.csv) and [per-file counts](results/exposure/files.csv) show independent as well as incremental reach.

## Retrospective workload selection

This replay uses the saved full-run medians to reveal only four training labels. The other ten jobs remain reserved for scoring. The number of jobs is fixed across the three strategies. The instruction cost of those jobs can differ substantially. Physical probes have separate measurements and stopping decisions.

| Build | Active error | Cheapest error | Random median error | Active cost | Cheapest cost |
|---|---|---|---|---|---|
| mib | 0.210 pp | 1.102 pp | 1.102 pp | 7.45% | 2.45% |
| digits | 0.337 pp | 1.029 pp | 0.472 pp | 5.57% | 2.45% |
| smaps | 0.156 pp | 0.280 pp | 0.280 pp | 7.09% | 2.45% |
| filemap | 0.217 pp | 0.217 pp | 0.263 pp | 2.45% | 2.45% |
| batch | 0.191 pp | 0.190 pp | 0.211 pp | 2.76% | 2.45% |
| stack | 0.159 pp | 0.522 pp | 0.181 pp | 4.80% | 2.45% |
| guided | 0.467 pp | 0.604 pp | 0.544 pp | 2.96% | 2.45% |
| locality | 0.682 pp | 0.729 pp | 0.757 pp | 2.96% | 2.45% |
| vmlookup | 0.211 pp | 0.117 pp | 0.240 pp | 4.43% | 2.45% |
| tuned | 0.283 pp | 0.589 pp | 0.581 pp | 3.59% | 2.45% |
| adapted | 0.271 pp | 0.456 pp | 0.399 pp | 3.59% | 2.45% |
| pairwrite | 0.336 pp | 0.605 pp | 0.383 pp | 4.15% | 2.45% |
| reportpair | 1.142 pp | 1.404 pp | 1.208 pp | 4.15% | 2.45% |

Errors are mean absolute differences on ten reserved cases. The random column is the median over 64 fixed permutations. Cost is a share of baseline events for the full 35-job panel, including guest userspace and excluding startup and profiling. [All budgets](results/replay-budget.csv) range from zero through 25 jobs. Combined builds begin with predictions from prior changes.

## What the builds covered

Linux 6.12.123 has **86,682 regular files** in this archive, including documentation and tools. Of these, 61,376 have C, header, assembly or Rust suffixes. Each path counts once across revisions, including revisions where its contents differ. Generated outputs and symbolic links are outside these totals.

Across 27 builds, 21,956 distinct files were primary compiler inputs. x86-64 accounted for 18,893. Arm64 accounted for 8,295, including 5,232 paths shared with x86-64.

Kbuild command records for 27 builds name 39,381 source and include paths. Debug information maps linked function entries to 22,615 files. In 19 profiled revisions, 503 paths had a uniquely located function called more often in a job than in its control. The x86-64 coverage recordings together reached 2,425 paths.

The sets overlap. A header can have line hits with no standalone object, and inlined code may have no visible function calls. [Directory totals](results/tree.csv) and the [full file-by-build table](results/release-files.csv.gz) distinguish these layers. Blank cells indicate no positive evidence in these recordings.

## Shared binaries with verifiable source

Out of 8,212 distinct binary hashes, 8,148 occur in more than one build. **8,140 of these** have at least one mapped source file whose path and bytes agree in every matching context. This includes 8,136 of 8,144 shared module hashes.

The [per-binary table](results/shared-source.csv.gz) covers 36,241 distinct pairs of a repeated binary hash and a mapped path. Across these pairs, 36,241 passed the agreement check, 0 had incomplete mappings and 0 lacked a single verified source version. The accepted pairs represent 20,645 distinct path and content combinations. The test uses function-entry locations and recorded source bytes. It says nothing about the rest of the software configuration or the workloads it ran.

Use [shared source extraction](README.md#extract-a-source-file-without-guessing-the-build) to list the exact paths and see which input hashes support them.

## Which workloads exercise a source file?

For each profiled source file, select up to four jobs using only the 25 training traces and baseline costs. Each step maximizes the additional log-weighted call activity per event. The costs below are a share of the corresponding architecture’s 25-job baseline, excluding setup. Overlap counts names observed in the selected jobs and in the reserved jobs. Look up [all profiled files](results/file-jobs.csv) or ask the viewer which jobs cover a path.

For `mm/memory.c` the model selected the following workloads. A shared function name does not establish shared code paths or validate a change.

| Build | Jobs in order | Est. cost | Training names | Reserved names reached | Cheapest set, overlap and cost |
|---|---|---|---|---|---|
| base | netdev fork redis sqlwal | 7.63% | 34/35 | 33/35 | 30/35 at 2.82% |
| locality | netdev fork redis smaps | 5.41% | 28/32 | 28/32 | 27/32 at 2.82% |
| armbase | netdev fork redis sqlwal | 7.56% | 37/38 | 36/38 | 30/38 at 2.56% |
| tuned | netdev fork redis smaps | 5.41% | 28/32 | 28/32 | 27/32 at 2.82% |
| adapted | netdev fork redis smaps | 5.41% | 28/32 | 28/32 | 27/32 at 2.82% |

The comparison chooses the same number of cheapest jobs with activity in that file. It can cost less. Both strategies see the same training traces. Only after selecting the jobs does the replay count names in the reserved panel.

## Measurement integrity

Replaying the saved serial logs and counter files checked 9,632 intervals across 583 counted boots, including the small control in each boot. Userspace instruction counts ranged from 0.986 to 1.134 times their within-architecture, same-job median. This ratio is diagnostic. See [per-boot checks](results/interval-checks.csv).

An initial additional application pair had an invalid measurement boundary on one side. The analysis excluded both original observations and repeated the pair with unchanged inputs. The original forecast stayed fixed. The [original logs and explanation](rejected/marker-intervals-01/README.md) are preserved. The new checks were introduced after this observation and were applied to the earlier measurements too.

In the five-kernel formatter study, the control failed the interval check in group 5. We excluded all 4 submitted guests from that attempt. We restarted all 5 guests with the same order and frozen predictions. The [failed control and the original logs](rejected/formatter-g05-marker-01/README.md) remain available for verification.

## How far could a forecast be off?

This retrospective check keeps the initial prediction fixed for each job. It estimates a typical upper error from the training outcomes after removing all active probes. For n available residuals, use absolute error at ascending rank ceil(0.90 × (n + 1)). The interval extends by that many percentage points on both sides of a prediction.

It takes the remaining training observations to set the width. These intervals were unavailable at the instant of the early forecast. Selection and related workloads can shift the error distribution. A wide band can cover every test and still be uninformative. The nominal quantile does not confer a 90% probability of coverage on another program.

| Build | Calibration jobs | Half-width | Inside | Outside | Excluded zero |
|---|---|---|---|---|---|
| mib | 23 | 0.435 pp | 9/10 | sqlread | 2 |
| digits | 21 | 0.329 pp | 7/10 | sqlread redissync ps | 2 |
| smaps | 24 | 0.824 pp | 10/10 | — | 1 |
| filemap | 21 | 0.864 pp | 10/10 | — | 4 |
| batch | 21 | 0.434 pp | 7/10 | du gitdiff redissync | 2 |
| stack | 25 | 0.918 pp | 10/10 | — | 3 |
| guided | 21 | 1.860 pp | 10/10 | — | 10 |
| locality | 21 | 2.963 pp | 10/10 | — | 10 |
| vmlookup | 21 | 0.374 pp | 5/10 | du gitdiff free iostat nettools | 7 |
| armstack | 21 | 1.217 pp | 9/10 | collector | 3 |
| tuned | 25 | 1.778 pp | 9/10 | collector | 10 |
| adapted | 25 | 1.180 pp | 9/10 | collector | 10 |
| plainopt | 25 | 0.540 pp | 10/10 | — | 10 |
| broadstack | 21 | 0.295 pp | 10/10 | — | 4 |
| broadopt | 21 | 0.881 pp | 10/10 | — | 10 |
| pairwrite | 21 | 0.930 pp | 10/10 | — | 1 |
| reportpair | 21 | 16.557 pp | 10/10 | — | 0 |

The [case table](results/band-cases.csv) lists every held-out error and the [summary](results/error-bands.csv) flags changes that went in the opposite direction even when the interval excluded zero.

## Learning binary-to-source associations

Each revision is evaluated with its path labels hidden. Earlier uniquely named functions in the same module vote in the closest group by architecture, configuration, size and binding. A new name or conflicting vote leads to abstention. Verified debug locations remain authoritative. The model then learns the current labels, including corrections.

The denominator below includes uniquely named functions with a known path. The edited column counts only functions mapped to patched source files. Large numbers of repeated functions make within-configuration accuracy an optimistic guide to a new platform.

| Build | Eligible | Predicted | Wrong | Abstained | Edited correct / eligible |
|---|---|---|---|---|---|
| base | 64,335 | 0 | 0 | 64,335 | — |
| mib | 64,336 | 64,335 | 0 | 1 | 9 / 10 |
| digits | 64,335 | 64,335 | 0 | 0 | 49 / 49 |
| smaps | 64,334 | 64,334 | 0 | 0 | 44 / 44 |
| filemap | 64,334 | 64,334 | 0 | 0 | 90 / 90 |
| batch | 64,335 | 64,335 | 0 | 0 | 21 / 21 |
| stack | 64,335 | 64,335 | 0 | 0 | 103 / 103 |
| coverage | 66,981 | 62,400 | 95 | 4,581 | — |
| guided | 65,001 | 64,356 | 1 | 645 | — |
| locality | 64,853 | 64,773 | 0 | 80 | — |
| armbase | 139,625 | 37,256 | 364 | 102,369 | — |
| plainbase | 64,069 | 64,066 | 0 | 3 | — |
| vmlookup | 64,335 | 64,335 | 0 | 0 | 82 / 82 |
| armstack | 139,625 | 139,625 | 0 | 0 | 105 / 105 |
| tuned | 64,857 | 64,855 | 0 | 2 | 103 / 103 |
| refreshcov | 66,981 | 66,981 | 0 | 0 | 108 / 108 |
| adapted | 64,860 | 64,860 | 0 | 0 | 104 / 104 |
| plainopt | 64,590 | 64,590 | 1 | 0 | 103 / 103 |
| broadbase | 386,041 | 109,264 | 44 | 276,777 | — |
| broadstack | 386,041 | 386,041 | 0 | 0 | 103 / 103 |
| broadpilot | 82,962 | 81,861 | 57 | 1,101 | — |
| broadcov | 82,932 | 82,917 | 0 | 15 | — |
| broadopt | 386,567 | 386,534 | 1 | 33 | 103 / 103 |
| zpages | 386,041 | 386,041 | 0 | 0 | 55 / 55 |
| joint | 386,567 | 386,567 | 0 | 0 | 158 / 158 |
| pairwrite | 64,335 | 64,335 | 0 | 0 | 49 / 49 |
| reportpair | 64,335 | 64,335 | 0 | 0 | 103 / 103 |

The first build supplies the initial examples. [All cohorts and previous-build baseline](results/location-prediction.csv) include ambiguous and unlabelled totals. The prediction and training records can be replayed from the build indexes.

### Updating the file predictor

The last update in a prefix of 24 revisions, ending at `zpages`, took a median 98.10 CPU seconds when we restored prior labels from checked indexes. Recomputing all historical scores took 182.45 CPU seconds. Every prediction record agreed.

Median CPU time saved across 2 [paired comparisons](analysis/registration/path-cost24.json) was 44.88% (range 40.05% to 49.70%). We alternated method order. This small sample times just the file predictor. It excludes kernel builds, workload runs, journal checks, other models and publication. A full audit still replays every score.

## Compiler inputs

Kbuild records direct and transitive input dependencies. These include headers that have no separate compiled function. Counts omit generated or external paths. The same dependency can be shared by many objects. Execution evidence is reported separately.

| Build | Objects | Release files | File edges | Config references |
|---|---|---|---|---|
| base | 2,980 | 6,790 | 1,827,935 | 1,919,810 |
| mib | 2,980 | 6,790 | 1,827,935 | 1,919,810 |
| digits | 2,980 | 6,790 | 1,827,935 | 1,919,810 |
| smaps | 2,980 | 6,790 | 1,827,935 | 1,919,810 |
| filemap | 2,980 | 6,790 | 1,827,935 | 1,919,810 |
| batch | 2,980 | 6,790 | 1,827,935 | 1,919,810 |
| stack | 2,980 | 6,790 | 1,827,935 | 1,919,810 |
| coverage | 2,984 | 6,795 | 1,830,014 | 1,921,991 |
| guided | 2,980 | 6,790 | 1,827,935 | 1,919,810 |
| locality | 2,980 | 6,790 | 1,827,935 | 1,919,810 |
| armbase | 8,317 | 15,428 | 5,190,981 | 5,564,766 |
| plainbase | 2,976 | 6,784 | 1,825,211 | 1,917,625 |
| vmlookup | 2,980 | 6,790 | 1,827,935 | 1,919,810 |
| armstack | 8,317 | 15,428 | 5,190,981 | 5,564,766 |
| tuned | 2,980 | 6,790 | 1,827,935 | 1,919,810 |
| refreshcov | 2,984 | 6,795 | 1,830,014 | 1,921,991 |
| adapted | 2,980 | 6,790 | 1,827,935 | 1,919,810 |
| plainopt | 2,976 | 6,784 | 1,825,211 | 1,917,625 |
| broadbase | 18,975 | 34,150 | 12,755,378 | 13,473,753 |
| broadstack | 18,975 | 34,150 | 12,755,378 | 13,473,753 |
| broadpilot | 3,775 | 7,961 | 2,317,188 | 2,439,490 |
| broadcov | 3,771 | 7,957 | 2,314,515 | 2,436,511 |
| broadopt | 18,975 | 34,150 | 12,755,378 | 13,473,753 |
| zpages | 18,975 | 34,150 | 12,755,378 | 13,473,753 |
| joint | 18,975 | 34,150 | 12,755,378 | 13,473,753 |
| pairwrite | 2,980 | 6,790 | 1,827,935 | 1,919,810 |
| reportpair | 2,980 | 6,790 | 1,827,935 | 1,919,810 |

A second incremental build and link in the same workspace reproduced the image, debug ELF, source index and modules byte for byte on 8 revisions. The [Kbuild table](results/kbuild.csv) lists these revisions. This check used the original toolchain and build paths.

## Rebuilds that did not match

These relocated builds finished but failed the exact comparison. Only the original images are associated with the measurements. The differing section lists compare file-backed ELF contents. Matching code in one section is insufficient to establish an identical binary.

| Build | Different outputs | Different ELF sections | Different modules | GCC profiles accepted |
|---|---|---|---|---|
| [adapted](analysis/diagnostics/adapted/diagnostic.json) | elf, image, build_id, text, image_bytes | 40 including .text | 0 | 437 |
| [locality](analysis/diagnostics/locality/diagnostic.json) | elf, image, build_id | .debug_info, .debug_line, .notes | 0 | 437 |
| [stack](analysis/diagnostics/stack/diagnostic.json) | elf, image, build_id | .debug_info, .debug_line, .notes, .rodata | 9 | — |

The first `adapted` replay applied extra inlining to `fs/proc/task_mmu.o`, `fs/seq_file.o`. These objects used ordinary inlining in the measured kernel. See the [inlining records](analysis/diagnostics/adapted/inline.json) and [recipe correction](METHODS.md#which-compiler-settings-belong-to-refreshed-files).

## Rebuilding in new directories

Each run below began with the upstream archive, an empty object directory and a compact build recipe. For profile-guided builds the compiler reused the training counters in the recipe. It rebuilt the kernel and every configured module. Checks covered the boot image, debug ELF, executable section, build ID, configuration and module bytes. The host and toolchain stayed the same.

| Build recipe | GCC profiles applied | Modules matched | Boot image SHA-256 |
|---|---|---|---|
| [adapted](analysis/recipes/adapted/recipe.zip) | 437 | 9 | 81e8e71b4072e24a61995aded916274db4ee2726150874831842040ca27c1e12 |
| [plainopt](analysis/recipes/plainopt/recipe.zip) | 432 | 9 | 71b55d678c96b5fe06a43e9cf7358cbe9698d4402a62a3501fb31fb1a63bc171 |
| [stack](analysis/recipes/stack/recipe.zip) | 0 | 9 | 2dd2948a7a8675131fbe9e7421bb8b29759832fbb15ba39b05dcdf1e25023841 |
| [tuned](analysis/recipes/tuned/recipe.zip) | 434 | 9 | 530b388d2ca3bbf2ec4375d4d1ae74e0d115b1c064539ab95c194fb0b481af28 |

[Checksums](results/clean-rebuilds.csv) and the build logs under `analysis/recipes` let you compare a replay. A binary match allows reuse of the original workload evidence. It says nothing about performance on other machines.

## Predicting a source line after a change

The model sees the current function name, module, code size, binding, architecture, configuration and reviewed source edits. It can copy a previous entry line or follow identical text to a new line. Only an earlier compiler label can supply a location. Each kernel's labels become training data after scoring.

For 2 new builds the forecasts were recorded before registration. We read their symbol tables separately and checked the predicted locations against the compiler index later. This is a test of transfer across builds. Many functions recur unchanged.

| Build | Returning | Copy last, exact | Align closest, exact | Learned, exact | Wrong line | Wrong file |
|---|---|---|---|---|---|---|
| pairwrite | 64,333 | 64,100 | 64,320 | 64,321 | 12 | 0 |
| reportpair | 64,333 | 64,326 | 64,333 | 64,333 | 0 | 0 |

Across 128,666 returning function observations the learned choice matched **128,654** file and line pairs. Relative to copying the last location it changed the number of exact matches by +228. Relative to the closest build with line alignment, the change was +1. Another 0 verified observations had no earlier label for the same function and module. They received no estimate.

Groups overlap. A transition means that the file from the last observed location changed edition. The last three columns count exact matches among offers. Missing or generated locations and repeated names are accounted for separately in the download.

| Population | Verified labels | Offers | Copy last | Align closest | Learned |
|---|---|---|---|---|---|
| All verified functions | 128,666 | 128,666 | 128,426 | 128,653 | 128,654 |
| Built into the kernel | 128,406 | 128,406 | 128,166 | 128,393 | 128,394 |
| Loadable modules | 260 | 260 | 260 | 260 | 260 |
| First on this architecture | 0 | 0 | 0 | 0 | 0 |
| Compiler labels in edited files | 152 | 152 | 124 | 152 | 152 |
| Changed source since last label | 155 | 155 | 120 | 155 | 155 |
| Different entry proposals | 282 | 282 | 51 | 278 | 279 |
| No correct location among candidates | 9 | 9 | 0 | 0 | 0 |

An exact match identifies the line the compiler assigned to the function entry. Inlining and macros can put it in a different file from the apparent function definition. The explorer opens only verified locations. Ask `Line history for seq_put_decimal_ull_width` to follow one example.

[Plan](models/line-transfer/plan.json) · [Method](METHODS.md#learning-to-transfer-source-lines) · [All groups](results/line-transfer.csv) · [Edited files and disagreement examples](results/line-examples.csv) · [Weights after each build](results/line-weights.csv)

## Locating an entry the model has never seen

The returning-function study needs an earlier label for the same name and module. This experiment starts when that label is missing. The source ranker first proposes a file. If the text contains a matching definition, a second model chooses the name, the opening brace or the first token after the brace. A file mismatch counts as a miss. Only verified compiler entries open in the source viewer.

Rows marked **Transfer** used the actual executable symbols and compiler inputs. Their proposed locations were recorded before the build joined the journal. Historical rows teach the model and illustrate its behavior. The three rules and the model below use exactly the same eligible cases. The tested column also includes entries where no line was available to choose.

| Build | Stage | Tested | Eligible | Name | Brace | First token | Model | Gained / lost vs brace |
|---|---|---|---|---|---|---|---|---|
| mib | History | 1 | 1 | 0 | 1 | 0 | 1 | 0 / 0 |
| coverage | History | 4,581 | 4,075 | 327 | 3,534 | 42 | 3,534 | 0 / 0 |
| guided | History | 644 | 360 | 72 | 44 | 38 | 105 | 62 / 1 |
| locality | History | 79 | 64 | 27 | 11 | 3 | 38 | 27 / 0 |
| armbase | History | 102,343 | 83,458 | 3,026 | 80,208 | 158 | 82,806 | 2,598 / 0 |
| plainbase | History | 3 | 3 | 0 | 2 | 0 | 2 | 0 / 0 |
| tuned | History | 2 | 0 | 0 | 0 | 0 | 0 | 0 / 0 |
| broadbase | History | 276,641 | 225,496 | 9,024 | 179,466 | 816 | 186,041 | 6,576 / 1 |
| broadpilot | History | 1,092 | 1,017 | 84 | 872 | 7 | 956 | 84 / 0 |
| broadopt | History | 33 | 23 | 3 | 4 | 4 | 7 | 3 / 0 |

[All cohorts](results/first-lines.csv) · [Reliability by score](results/first-lines-confidence.csv) · [Method](METHODS.md#first-appearances-in-a-new-build)

## Where did previously unseen functions come from?

The first build initializes memory. The table below tests only identities without an earlier verified file. In a separate replay, a guess needs either a unique earlier compiler family or previously known neighbors pointing to the same path on both sides in link order. A conflict with the family vote prevents a guess. Paths from this build are hidden until scoring. Every navigation link still uses verified DWARF information.

| Build | Eligible new | Offered | Correct | Wrong | Withheld |
|---|---|---|---|---|---|
| mib | 1 | 1 | 1 | 0 | 0 |
| coverage | 4,581 | 3,932 | 3,654 | 278 | 649 |
| guided | 645 | 499 | 383 | 116 | 146 |
| locality | 79 | 71 | 71 | 0 | 8 |
| armbase | 102,369 | 1,239 | 1,099 | 140 | 101,130 |
| plainbase | 3 | 3 | 3 | 0 | 0 |
| tuned | 2 | 2 | 0 | 2 | 0 |
| broadbase | 276,773 | 7,110 | 7,063 | 47 | 269,663 |
| broadpilot | 1,092 | 942 | 888 | 54 | 150 |
| broadopt | 33 | 27 | 15 | 12 | 6 |

A first appearance in this replay means a new module and name combination. It can be a compiler clone of a familiar function. The [separate family and neighbor results](results/new-locations.csv) show how often each rule was useful. A file with no earlier labels cannot be recovered from this dictionary.

## Can it find the file for a new function?

This replay gives the learner the exact source and compiler input list. It hides today’s debug locations. A logistic model fitted on previous builds ranks source files that mention the function. Only an unambiguous high-scoring proposal counts. The simple rule takes the sole definition-shaped match when one exists.

Of 385,578 new module and name combinations with known answers, the model offered 314,695 files. It got **314,563 correct**, made **132 errors** and withheld 70,883. The simple rule offered 314,103, with 313,972 correct and 131 errors. The model gained 2,012 correct matches and lost 1,421 that the simple rule found.

| First build | New names | True file present | Correct | Wrong | Withheld | Within 3 lines | Simple rule correct |
|---|---|---|---|---|---|---|---|
| mib | 1 | 1 | 1 | 0 | 0 | 1 | 1 |
| coverage | 4,581 | 4,259 | 4,067 | 16 | 498 | 3,780 | 4,211 |
| guided | 645 | 578 | 362 | 0 | 283 | 156 | 548 |
| locality | 79 | 73 | 64 | 0 | 15 | 41 | 69 |
| armbase | 102,369 | 87,631 | 83,496 | 15 | 18,858 | 80,276 | 83,215 |
| plainbase | 3 | 3 | 3 | 0 | 0 | 2 | 3 |
| tuned | 2 | 2 | 0 | 0 | 2 | 0 | 2 |
| broadbase | 276,773 | 239,010 | 225,519 | 101 | 51,153 | 180,606 | 224,883 |
| broadpilot | 1,092 | 1,043 | 1,028 | 0 | 64 | 941 | 1,010 |
| broadopt | 33 | 33 | 23 | 0 | 10 | 12 | 30 |

The line check counts correct files whose proposed name token is within three lines of the outermost debug entry. A token can be a call, a declaration or a definition. Neither this model nor the simple rule supplies navigation links. See [all cohorts](results/source-ranking.csv) and [coefficients after each build](results/ranking-fit.csv).

## Which file assignments needed a second look?

This test allows checking the first 1% of accepted first-time proposals per revision, rounded down. It hides the answers until the review order is fixed. A flagged mistake counts only when the verified file differs. The tool opens the debug entry for every source link, including those it ranked incorrectly.

Each rule column gives the number of mistaken assignments found within that same budget. **Score** starts from the weakest source match. **Learned** uses earlier mistakes to adjust the order. **Inputs** starts with proposals inconsistent with a complete module input list, then uses the original score. **Both** applies the learned order inside those groups. **Uniform** is the expected count for a random sample of that size.

| Build | Phase | Proposed | Wrong | Checked | Uniform | Score | Learned | Inputs | Both | Missed |
|---|---|---|---|---|---|---|---|---|---|---|
| coverage | design | 4,083 | 16 | 40 | 0.16 | 2 | 2 | 2 | 2 | 14 |
| guided | design | 362 | 0 | 3 | 0.00 | 0 | 0 | 0 | 0 | 0 |
| armbase | design | 83,511 | 15 | 835 | 0.15 | 4 | 0 | 4 | 0 | 15 |
| broadbase | transfer | 225,620 | 101 | 2,256 | 1.01 | 12 | 31 | 67 | 66 | 35 |
| broadpilot | transfer | 1,028 | 0 | 10 | 0.00 | 0 | 0 | 0 | 0 | 0 |

The design rows informed the choice of model. [Weights before the wider build](models/review/pre-wide.json) and [the full 1% and 5% comparison](results/source-review.csv) separate these cases from transfer. A low score for review does not certify an assignment. Even a highly accurate file predictor can make mistakes that are hard to rank.

## Reading the module build records

This second model uses the object files that Kbuild linked into each module, the headers those objects included and nearby names in the same linked section. The Arm64 pilot held out whole modules by a fixed hash of their names. That configuration informed the design. The model then refit on the Arm64 labels for transfer to the wider x86-64 build.

Each file column gives correct / wrong. The first rule looks for a sole definition-shaped match across the build. The second restricts matches to the module’s inputs. The learned rule supplements those matches only when earlier examples support doing so. The line comparisons count exact matches on the second rule’s proposals. Supplemental guesses never supply a line.

| Cohort | Names | Build-wide | Module inputs | With learning | Withheld | Token line | Brace line | Learned line |
|---|---|---|---|---|---|---|---|---|
| Arm64 pilot holdout | 13,564 | 11,738 / 0 | 11,944 / 0 | 12,528 / 6 | 1,030 | 466 | 11,462 | 11,799 |
| New wide modules | 259,629 | 210,958 / 99 | 218,680 / 32 | 236,913 / 1,877 | 20,839 | 9,195 | 177,900 | 184,642 |
| Repeat modules after edits | 306,171 | 251,393 / 102 | 259,829 / 38 | 271,641 / 224 | 34,306 | 10,714 | 211,867 | 213,513 |

The [component results](results/module-ranking.csv) include incomplete compiler references, added matches and lost line predictions. The wider-build transfer counts only modules absent from earlier builds. The repeat after the edits checks consistency on familiar modules. Only verified entries are used for source navigation.

### Tracing generated inputs to linked modules

The original compiler graph follows release files. Some components are generated during the build. We followed their Kbuild source declarations and retained the command file, object and generated source. All recorded component references in the builds below now have primary input paths. This extra evidence is available during source lookup. It did not change the forecasts or supply a missing function label during scoring.

| Build | Modules | Primary object references | Generated objects | Additional source paths |
|---|---|---|---|---|
| [armstack](analysis/linked/armstack.json) | 1,307 | 3,949 | 11 | 2 |
| [broadbase](analysis/linked/broadbase.json) | 6,800 | 15,218 | 13 | 6 |
| [broadstack](analysis/linked/broadstack.json) | 6,800 | 15,218 | 13 | 6 |
| [broadopt](analysis/linked/broadopt.json) | 6,800 | 15,218 | 13 | 6 |
| [zpages](analysis/linked/zpages.json) | 6,800 | 15,218 | 13 | 6 |

Try `Show inputs for lib/raid6/raid6_pq.ko` in the explorer and open `@build/lib/raid6/tables.c`. This generated data file can have no function entry at all. A link record cannot tell us whether the driver was loaded.

### Which proposed paths would the tool withhold?

A second pass uses earlier verified outcomes to decide which suggestions to keep. It asks for 50 scored answers in the same evidence class, at most 2% errors overall and at most 5% in the most recent revision with at least 25 answers. A new family match gets a separate history from neighbors alone. These thresholds were chosen after seeing the first ten revisions. Their performance on those ten is retrospective. A past error rate gives no guarantee for a different architecture or build.

| Build | Stage | Eligible | Offered | Wrong | Withheld correct | Withheld wrong |
|---|---|---|---|---|---|---|
| mib | design replay | 1 | 0 | 0 | 1 | 0 |
| coverage | design replay | 4,581 | 0 | 0 | 3,654 | 278 |
| guided | design replay | 645 | 304 | 0 | 79 | 116 |
| locality | design replay | 79 | 61 | 0 | 10 | 0 |
| armbase | later revision | 102,369 | 126 | 4 | 977 | 136 |
| plainbase | later revision | 3 | 1 | 0 | 2 | 0 |
| tuned | later revision | 2 | 0 | 0 | 0 | 2 |
| broadbase | later revision | 276,773 | 6,312 | 19 | 770 | 28 |
| broadpilot | later revision | 1,092 | 137 | 0 | 751 | 54 |
| broadopt | later revision | 33 | 14 | 0 | 1 | 12 |

[Full filter results](results/location-filter.csv) include the earlier evidence phase, abstentions and a digest of each proposed set. Every correction comes from the matched binary's verified labels.

## Workload-guided compilation

GCC confirmed profile feedback on 437 objects and 6,982 functions, with 246,621 edge counts read. 4 objects used the ordinary compiler settings. See the independent change table for measured effects.

The next compiler build applied larger inlining budgets in 48 of 48 selected C units. The selected units accounted for 14,015,603 original training calls out of 15,296,048 in eligible files. See [source reach](results/source-reach.csv) for the per-subsystem denominators.

## Selected source changes by workload

9 fresh matched pairs on x86_64. Rows are ordered by median reduction in kernel instruction events.

| Workload | Split | Median | Range | Fewer |
|---|---|---|---|---|
| Extended TCP and IP counters | train | -37.79% | -38.20% to -37.18% | 9/9 |
| SNMP and UDP counters | train | -16.10% | -16.44% to -15.15% | 9/9 |
| Combined metrics scrape | holdout | -9.83% | -10.48% to -9.42% | 9/9 |
| Process mapping reports | train | -5.20% | -5.55% to -4.94% | 9/9 |
| net-tools protocol report | holdout | -4.14% | -4.62% to -2.77% | 9/9 |
| Memory and VM counters | train | -3.10% | -3.71% to -2.86% | 9/9 |
| procps process listing | holdout | -1.51% | -1.81% to -1.44% | 9/9 |
| sysstat process sampling | train | -1.19% | -1.39% to -0.89% | 9/9 |
| Process status and accounting | train | -0.97% | -1.05% to -0.73% | 9/9 |
| CPU, disk and scheduler counters | train | -0.56% | -1.38% to -0.42% | 9/9 |
| procps free and vmstat | holdout | -0.44% | -0.62% to -0.05% | 9/9 |
| Network device counters | train | -0.23% | -0.90% to +0.18% | 6/9 |
| sysstat device statistics | holdout | -0.15% | -0.75% to +0.66% | 5/9 |
| Disk usage and allocation | holdout | -0.15% | -0.58% to +0.78% | 6/9 |
| Compile Python standard modules | train | -0.13% | -0.87% to +0.79% | 6/9 |
| HTTP loopback downloads | train | -0.12% | -0.38% to +0.46% | 5/9 |
| SQLite indexed reads | holdout | -0.08% | -1.56% to +1.87% | 6/9 |
| Git working tree diff | holdout | -0.07% | -1.40% to +0.71% | 5/9 |
| Unix socket exchanges | train | -0.04% | -0.36% to +0.35% | 5/9 |
| Two-process pipe stream | train | -0.04% | -0.25% to +0.20% | 6/9 |
| Redis synchronous requests | holdout | -0.04% | -0.73% to +0.85% | 5/9 |
| Local UDP datagrams | train | -0.01% | -0.16% to +0.54% | 5/9 |
| Tar and gzip round trip | train | 0.00% | -0.22% to +0.15% | 4/9 |
| Copy Linux sources to ext4 | train | +0.01% | -2.45% to +0.66% | 3/9 |
| Find and stat the source tree | train | +0.01% | -0.32% to +0.31% | 4/9 |
| GNU make, GCC and linker | train | +0.03% | -0.46% to +0.59% | 3/9 |
| Fork and exec shell commands | train | +0.04% | -0.93% to +0.82% | 4/9 |
| net-tools interface report | train | +0.06% | -0.54% to +0.88% | 4/9 |
| SQLite WAL transactions | train | +0.06% | -5.48% to +2.33% | 4/9 |
| GNU grep recursive code search | train | +0.09% | -0.10% to +0.29% | 3/9 |
| ext4 buffered write and sync | train | +0.16% | -0.15% to +0.25% | 1/9 |
| Git add, commit and status | train | +0.17% | -0.93% to +0.97% | 3/9 |
| Redis pipelined SET and GET | train | +0.22% | -0.84% to +0.58% | 3/9 |
| File-backed mmap and sync | holdout | +0.26% | -0.68% to +0.82% | 3/9 |
| SQLite temporary database | train | +0.92% | -1.06% to +1.57% | 3/9 |

## Arm64 selected changes by workload

7 fresh matched pairs on arm64. Rows are ordered by median reduction in kernel instruction events.

| Workload | Split | Median | Range | Fewer |
|---|---|---|---|---|
| Extended TCP and IP counters | train | -43.79% | -44.04% to -42.96% | 7/7 |
| SNMP and UDP counters | train | -18.74% | -19.31% to -17.50% | 7/7 |
| Combined metrics scrape | holdout | -13.90% | -14.18% to -13.70% | 7/7 |
| Process mapping reports | train | -10.43% | -10.47% to -9.87% | 7/7 |
| net-tools protocol report | holdout | -4.36% | -4.65% to -4.00% | 7/7 |
| Memory and VM counters | train | -3.77% | -3.85% to -2.77% | 7/7 |
| procps process listing | holdout | -1.56% | -1.71% to -1.28% | 7/7 |
| Redis pipelined SET and GET | train | -1.32% | -2.04% to +0.61% | 5/7 |
| ext4 buffered write and sync | train | -1.23% | -6.83% to +1.11% | 5/7 |
| sysstat process sampling | train | -1.12% | -1.33% to -1.05% | 7/7 |
| Process status and accounting | train | -1.09% | -1.56% to -0.51% | 7/7 |
| CPU, disk and scheduler counters | train | -0.65% | -1.44% to -0.17% | 7/7 |
| SQLite WAL transactions | train | -0.37% | -13.57% to +5.58% | 4/7 |
| Local UDP datagrams | train | -0.33% | -0.76% to +1.44% | 5/7 |
| Unix socket exchanges | train | -0.28% | -2.85% to +0.40% | 4/7 |
| procps free and vmstat | holdout | -0.23% | -0.54% to -0.09% | 7/7 |
| Redis synchronous requests | holdout | -0.23% | -7.23% to +7.18% | 5/7 |
| sysstat device statistics | holdout | -0.17% | -0.39% to +0.08% | 6/7 |
| Git working tree diff | holdout | -0.12% | -0.26% to +0.07% | 6/7 |
| net-tools interface report | train | -0.12% | -0.23% to +0.13% | 4/7 |
| Network device counters | train | -0.10% | -0.22% to +0.04% | 6/7 |
| Find and stat the source tree | train | -0.08% | -1.22% to 0.00% | 7/7 |
| Copy Linux sources to ext4 | train | -0.05% | -1.65% to +0.09% | 5/7 |
| Disk usage and allocation | holdout | -0.02% | -0.17% to +0.85% | 4/7 |
| Tar and gzip round trip | train | -0.01% | -0.08% to +0.40% | 4/7 |
| GNU grep recursive code search | train | +0.01% | -0.21% to +0.15% | 3/7 |
| SQLite indexed reads | holdout | +0.02% | -4.76% to +0.27% | 3/7 |
| Fork and exec shell commands | train | +0.04% | -0.52% to +0.80% | 3/7 |
| Git add, commit and status | train | +0.05% | -1.01% to +0.62% | 2/7 |
| SQLite temporary database | train | +0.08% | -0.39% to +7.26% | 2/7 |
| GNU make, GCC and linker | train | +0.12% | -0.31% to +0.82% | 2/7 |
| Two-process pipe stream | train | +0.15% | -0.09% to +0.40% | 2/7 |
| Compile Python standard modules | train | +0.17% | -10.02% to +8.53% | 3/7 |
| File-backed mmap and sync | holdout | +0.34% | -2.13% to +7.32% | 3/7 |
| HTTP loopback downloads | train | +0.60% | -4.17% to +2.76% | 2/7 |

## Follow-up combination by workload

7 fresh matched pairs on x86_64. Rows are ordered by median reduction in kernel instruction events.

| Workload | Split | Median | Range | Fewer |
|---|---|---|---|---|
| Extended TCP and IP counters | train | -40.76% | -41.18% to -40.26% | 7/7 |
| SNMP and UDP counters | train | -20.83% | -21.25% to -20.14% | 7/7 |
| Combined metrics scrape | holdout | -13.60% | -13.81% to -13.25% | 7/7 |
| net-tools protocol report | holdout | -9.76% | -10.14% to -9.53% | 7/7 |
| Process mapping reports | train | -8.63% | -8.91% to -8.21% | 7/7 |
| procps process listing | holdout | -8.04% | -8.19% to -7.86% | 7/7 |
| sysstat process sampling | train | -7.90% | -8.04% to -7.73% | 7/7 |
| Network device counters | train | -7.79% | -8.78% to -7.43% | 7/7 |
| Git working tree diff | holdout | -7.48% | -9.21% to -6.77% | 7/7 |
| CPU, disk and scheduler counters | train | -7.32% | -7.44% to -6.61% | 7/7 |
| Copy Linux sources to ext4 | train | -7.02% | -9.28% to -6.91% | 7/7 |
| Process status and accounting | train | -7.00% | -7.12% to -6.91% | 7/7 |
| Memory and VM counters | train | -6.95% | -8.03% to -6.63% | 7/7 |
| GNU make, GCC and linker | train | -6.88% | -7.52% to -6.57% | 7/7 |
| Git add, commit and status | train | -6.57% | -7.48% to -5.74% | 7/7 |
| net-tools interface report | train | -6.35% | -7.22% to -6.15% | 7/7 |
| Find and stat the source tree | train | -6.35% | -6.45% to -6.17% | 7/7 |
| Disk usage and allocation | holdout | -6.27% | -6.96% to -6.17% | 7/7 |
| SQLite WAL transactions | train | -6.20% | -8.55% to -5.39% | 7/7 |
| sysstat device statistics | holdout | -6.16% | -6.67% to -5.63% | 7/7 |
| procps free and vmstat | holdout | -6.12% | -6.43% to -5.55% | 7/7 |
| Fork and exec shell commands | train | -6.02% | -6.91% to -4.47% | 7/7 |
| SQLite indexed reads | holdout | -6.01% | -7.11% to -4.59% | 7/7 |
| Tar and gzip round trip | train | -6.00% | -6.55% to -5.93% | 7/7 |
| HTTP loopback downloads | train | -5.87% | -6.09% to -4.82% | 7/7 |
| Redis synchronous requests | holdout | -5.80% | -6.28% to -5.38% | 7/7 |
| SQLite temporary database | train | -5.72% | -7.04% to -4.72% | 7/7 |
| Compile Python standard modules | train | -5.59% | -6.58% to -4.95% | 7/7 |
| Two-process pipe stream | train | -5.33% | -5.44% to -5.15% | 7/7 |
| Local UDP datagrams | train | -5.21% | -5.57% to -5.06% | 7/7 |
| GNU grep recursive code search | train | -5.10% | -6.00% to -4.62% | 7/7 |
| Unix socket exchanges | train | -5.00% | -5.20% to -4.78% | 7/7 |
| Redis pipelined SET and GET | train | -4.93% | -5.59% to -4.76% | 7/7 |
| File-backed mmap and sync | holdout | -4.79% | -5.18% to -4.13% | 7/7 |
| ext4 buffered write and sync | train | -3.97% | -4.16% to -3.63% | 7/7 |

## Refreshed compiler feedback by workload

7 fresh matched pairs on x86_64. Rows are ordered by median reduction in kernel instruction events.

| Workload | Split | Median | Range | Fewer |
|---|---|---|---|---|
| Extended TCP and IP counters | train | -41.35% | -41.68% to -41.23% | 7/7 |
| SNMP and UDP counters | train | -20.91% | -21.55% to -20.23% | 7/7 |
| Combined metrics scrape | holdout | -15.33% | -15.59% to -15.25% | 7/7 |
| Process mapping reports | train | -10.92% | -11.21% to -10.77% | 7/7 |
| net-tools protocol report | holdout | -9.62% | -10.61% to -9.16% | 7/7 |
| procps process listing | holdout | -8.26% | -8.55% to -8.04% | 7/7 |
| sysstat process sampling | train | -8.07% | -8.16% to -7.90% | 7/7 |
| Network device counters | train | -7.62% | -7.96% to -7.34% | 7/7 |
| Git working tree diff | holdout | -7.58% | -7.69% to -6.48% | 7/7 |
| CPU, disk and scheduler counters | train | -7.36% | -7.91% to -7.25% | 7/7 |
| Memory and VM counters | train | -7.30% | -7.64% to -7.17% | 7/7 |
| Process status and accounting | train | -7.13% | -7.34% to -6.86% | 7/7 |
| Copy Linux sources to ext4 | train | -7.02% | -7.19% to -6.42% | 7/7 |
| GNU make, GCC and linker | train | -6.86% | -7.13% to -6.45% | 7/7 |
| Git add, commit and status | train | -6.68% | -7.50% to -6.54% | 7/7 |
| sysstat device statistics | holdout | -6.47% | -6.90% to -5.62% | 7/7 |
| Find and stat the source tree | train | -6.41% | -6.62% to -5.87% | 7/7 |
| net-tools interface report | train | -6.33% | -6.67% to -5.62% | 7/7 |
| Disk usage and allocation | holdout | -6.28% | -7.03% to -5.94% | 7/7 |
| procps free and vmstat | holdout | -6.15% | -6.77% to -5.90% | 7/7 |
| SQLite WAL transactions | train | -6.08% | -9.60% to -3.98% | 7/7 |
| SQLite indexed reads | holdout | -6.07% | -6.28% to -5.09% | 7/7 |
| Tar and gzip round trip | train | -5.95% | -6.10% to -5.71% | 7/7 |
| HTTP loopback downloads | train | -5.86% | -6.20% to -5.57% | 7/7 |
| SQLite temporary database | train | -5.73% | -6.16% to -5.02% | 7/7 |
| Redis synchronous requests | holdout | -5.72% | -6.02% to -4.66% | 7/7 |
| Redis pipelined SET and GET | train | -5.61% | -6.17% to -4.80% | 7/7 |
| Compile Python standard modules | train | -5.49% | -6.53% to -4.99% | 7/7 |
| Fork and exec shell commands | train | -5.28% | -7.21% to -4.78% | 7/7 |
| Local UDP datagrams | train | -5.25% | -5.56% to -4.44% | 7/7 |
| GNU grep recursive code search | train | -5.23% | -5.51% to -4.95% | 7/7 |
| Two-process pipe stream | train | -5.11% | -5.24% to -5.00% | 7/7 |
| Unix socket exchanges | train | -5.09% | -5.35% to -4.78% | 7/7 |
| File-backed mmap and sync | holdout | -4.84% | -5.36% to -4.14% | 7/7 |
| ext4 buffered write and sync | train | -4.06% | -4.21% to -3.74% | 7/7 |

## No entry hooks · optimized by workload

7 fresh matched pairs on x86_64. Rows are ordered by median reduction in kernel instruction events.

| Workload | Split | Median | Range | Fewer |
|---|---|---|---|---|
| Extended TCP and IP counters | train | -41.27% | -41.54% to -40.75% | 7/7 |
| SNMP and UDP counters | train | -20.92% | -21.21% to -20.47% | 7/7 |
| Combined metrics scrape | holdout | -13.42% | -13.92% to -13.01% | 7/7 |
| net-tools protocol report | holdout | -9.50% | -10.11% to -9.01% | 7/7 |
| Process mapping reports | train | -8.25% | -8.87% to -7.98% | 7/7 |
| procps process listing | holdout | -7.98% | -8.12% to -7.81% | 7/7 |
| sysstat process sampling | train | -7.63% | -7.83% to -7.56% | 7/7 |
| Git working tree diff | holdout | -7.46% | -7.86% to -6.96% | 7/7 |
| Network device counters | train | -7.31% | -8.09% to -7.21% | 7/7 |
| CPU, disk and scheduler counters | train | -7.19% | -7.71% to -6.72% | 7/7 |
| Memory and VM counters | train | -6.92% | -7.17% to -6.58% | 7/7 |
| Process status and accounting | train | -6.88% | -7.27% to -6.50% | 7/7 |
| GNU make, GCC and linker | train | -6.69% | -7.34% to -6.44% | 7/7 |
| Copy Linux sources to ext4 | train | -6.67% | -7.30% to -4.32% | 7/7 |
| SQLite WAL transactions | train | -6.60% | -9.25% to -4.37% | 7/7 |
| Git add, commit and status | train | -6.40% | -7.45% to -6.25% | 7/7 |
| procps free and vmstat | holdout | -6.28% | -6.56% to -5.79% | 7/7 |
| Find and stat the source tree | train | -6.24% | -6.60% to -5.52% | 7/7 |
| net-tools interface report | train | -6.10% | -6.61% to -4.93% | 7/7 |
| Disk usage and allocation | holdout | -6.09% | -6.39% to -5.83% | 7/7 |
| sysstat device statistics | holdout | -6.09% | -6.87% to -5.60% | 7/7 |
| SQLite indexed reads | holdout | -5.84% | -7.66% to -4.84% | 7/7 |
| Tar and gzip round trip | train | -5.76% | -5.94% to -5.56% | 7/7 |
| SQLite temporary database | train | -5.55% | -5.70% to -4.42% | 7/7 |
| Redis synchronous requests | holdout | -5.54% | -5.75% to -4.88% | 7/7 |
| Compile Python standard modules | train | -5.45% | -6.95% to -5.31% | 7/7 |
| Fork and exec shell commands | train | -5.39% | -5.84% to -4.33% | 7/7 |
| HTTP loopback downloads | train | -5.31% | -5.85% to -4.96% | 7/7 |
| Local UDP datagrams | train | -5.16% | -5.46% to -4.84% | 7/7 |
| GNU grep recursive code search | train | -5.09% | -5.48% to -4.33% | 7/7 |
| Unix socket exchanges | train | -4.99% | -5.08% to -4.91% | 7/7 |
| Two-process pipe stream | train | -4.91% | -5.21% to -4.82% | 7/7 |
| Redis pipelined SET and GET | train | -4.91% | -5.72% to -4.52% | 7/7 |
| File-backed mmap and sync | holdout | -4.76% | -5.15% to -4.39% | 7/7 |
| ext4 buffered write and sync | train | -3.88% | -4.07% to -3.65% | 7/7 |

## Wider x86-64 with source changes by workload

7 fresh matched pairs on x86_64. Rows are ordered by median reduction in kernel instruction events.

| Workload | Split | Median | Range | Fewer |
|---|---|---|---|---|
| Extended TCP and IP counters | train | -30.32% | -30.82% to -29.92% | 7/7 |
| SNMP and UDP counters | train | -16.23% | -16.61% to -16.03% | 7/7 |
| Combined metrics scrape | holdout | -9.40% | -9.80% to -9.05% | 7/7 |
| Process mapping reports | train | -4.98% | -5.49% to -4.79% | 7/7 |
| net-tools protocol report | holdout | -3.39% | -4.40% to -2.70% | 7/7 |
| Memory and VM counters | train | -3.04% | -3.22% to -2.92% | 7/7 |
| procps process listing | holdout | -1.58% | -1.76% to -1.47% | 7/7 |
| sysstat process sampling | train | -1.20% | -1.45% to -1.02% | 7/7 |
| Process status and accounting | train | -1.02% | -1.34% to +0.42% | 6/7 |
| CPU, disk and scheduler counters | train | -0.46% | -0.68% to +0.09% | 6/7 |
| Redis synchronous requests | holdout | -0.29% | -1.14% to +0.26% | 5/7 |
| SQLite WAL transactions | train | -0.29% | -1.64% to +3.10% | 4/7 |
| Disk usage and allocation | holdout | -0.23% | -0.58% to +0.50% | 4/7 |
| GNU make, GCC and linker | train | -0.18% | -0.47% to +0.14% | 6/7 |
| sysstat device statistics | holdout | -0.16% | -0.64% to +0.47% | 5/7 |
| net-tools interface report | train | -0.15% | -0.60% to +0.88% | 4/7 |
| Unix socket exchanges | train | -0.14% | -0.41% to +0.33% | 4/7 |
| procps free and vmstat | holdout | -0.12% | -0.53% to +0.30% | 4/7 |
| File-backed mmap and sync | holdout | -0.11% | -0.84% to +0.22% | 4/7 |
| Find and stat the source tree | train | -0.10% | -1.02% to +0.30% | 4/7 |
| GNU grep recursive code search | train | -0.09% | -0.32% to +0.38% | 4/7 |
| SQLite indexed reads | holdout | -0.07% | -2.14% to +0.12% | 5/7 |
| ext4 buffered write and sync | train | -0.07% | -0.16% to +0.26% | 5/7 |
| HTTP loopback downloads | train | -0.07% | -1.00% to +0.61% | 5/7 |
| Redis pipelined SET and GET | train | -0.03% | -0.47% to +0.75% | 4/7 |
| Two-process pipe stream | train | -0.02% | -0.22% to +0.24% | 4/7 |
| Local UDP datagrams | train | -0.01% | -0.38% to +0.30% | 5/7 |
| Git add, commit and status | train | 0.00% | -0.72% to +1.66% | 4/7 |
| Network device counters | train | +0.02% | -0.77% to +0.42% | 3/7 |
| SQLite temporary database | train | +0.03% | -0.39% to +0.20% | 3/7 |
| Tar and gzip round trip | train | +0.04% | -0.03% to +0.37% | 2/7 |
| Copy Linux sources to ext4 | train | +0.08% | -0.05% to +0.12% | 3/7 |
| Git working tree diff | holdout | +0.09% | -0.34% to +0.86% | 3/7 |
| Fork and exec shell commands | train | +0.29% | -0.96% to +0.57% | 3/7 |
| Compile Python standard modules | train | +0.57% | -0.86% to +0.98% | 3/7 |

## Wider x86-64 with source and compiler changes by workload

7 fresh matched pairs on x86_64. Rows are ordered by median reduction in kernel instruction events.

| Workload | Split | Median | Range | Fewer |
|---|---|---|---|---|
| Extended TCP and IP counters | train | -33.94% | -34.15% to -33.59% | 7/7 |
| SNMP and UDP counters | train | -20.95% | -21.40% to -20.52% | 7/7 |
| Combined metrics scrape | holdout | -13.50% | -13.98% to -13.17% | 7/7 |
| net-tools protocol report | holdout | -9.55% | -10.37% to -9.40% | 7/7 |
| Network device counters | train | -8.76% | -9.02% to -8.36% | 7/7 |
| Process mapping reports | train | -8.67% | -9.18% to -8.48% | 7/7 |
| procps process listing | holdout | -8.37% | -8.53% to -8.17% | 7/7 |
| sysstat process sampling | train | -8.28% | -8.43% to -8.15% | 7/7 |
| Git working tree diff | holdout | -7.61% | -9.00% to -7.36% | 7/7 |
| GNU make, GCC and linker | train | -7.31% | -7.54% to -6.79% | 7/7 |
| CPU, disk and scheduler counters | train | -7.29% | -7.85% to -6.93% | 7/7 |
| Memory and VM counters | train | -7.28% | -7.50% to -6.46% | 7/7 |
| Process status and accounting | train | -7.24% | -7.62% to -6.93% | 7/7 |
| Copy Linux sources to ext4 | train | -6.97% | -7.41% to -4.52% | 7/7 |
| Disk usage and allocation | holdout | -6.52% | -6.71% to -5.71% | 7/7 |
| Git add, commit and status | train | -6.51% | -7.23% to -5.70% | 7/7 |
| SQLite WAL transactions | train | -6.50% | -7.58% to -5.26% | 7/7 |
| procps free and vmstat | holdout | -6.42% | -6.88% to -6.10% | 7/7 |
| sysstat device statistics | holdout | -6.41% | -7.04% to -5.60% | 7/7 |
| Find and stat the source tree | train | -6.39% | -6.93% to -6.23% | 7/7 |
| net-tools interface report | train | -6.37% | -6.68% to -6.00% | 7/7 |
| SQLite indexed reads | holdout | -6.31% | -6.95% to -5.29% | 7/7 |
| Redis synchronous requests | holdout | -6.25% | -6.65% to -5.43% | 7/7 |
| Fork and exec shell commands | train | -6.17% | -6.53% to -5.42% | 7/7 |
| Tar and gzip round trip | train | -6.08% | -6.24% to -5.90% | 7/7 |
| SQLite temporary database | train | -6.05% | -6.80% to -5.94% | 7/7 |
| HTTP loopback downloads | train | -6.02% | -6.58% to -5.28% | 7/7 |
| Compile Python standard modules | train | -5.88% | -6.70% to -5.17% | 7/7 |
| Redis pipelined SET and GET | train | -5.75% | -7.00% to -5.50% | 7/7 |
| Local UDP datagrams | train | -5.51% | -5.98% to -5.01% | 7/7 |
| Two-process pipe stream | train | -5.45% | -5.66% to -5.15% | 7/7 |
| File-backed mmap and sync | holdout | -5.27% | -9.10% to -4.18% | 7/7 |
| GNU grep recursive code search | train | -5.19% | -6.12% to -4.34% | 7/7 |
| Unix socket exchanges | train | -4.99% | -5.64% to -4.76% | 7/7 |
| ext4 buffered write and sync | train | -4.14% | -4.52% to -4.03% | 7/7 |

## Reproduction

The saved experiment contains 27 registered builds and 740 completed guest boots, including validation and profiling. The logs contain 11,617 job intervals including controls, repeated runs and profiling. See [methods](METHODS.md), [data by build](results/builds.csv), [raw pairs](results/raw-pairs.csv) and [forecasts](results/forecasts.csv).

Ledger head

5b7ddeda6f034dd46af6c19776a4c72f865372770404216c0108cca38901148e
