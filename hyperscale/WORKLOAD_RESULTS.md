# Forecasting Linux kernel work before booting a changed image

**The forecasts helped choose what to measure first. They were unreliable
at spotting individual increases in kernel work.** Across four Linux 6.12
releases, a shortlist of three builds matched the mean results from
the full lists on held-out cycles. On Linux 6.13.12 the model missed all
28 individual increases above 0.5% in eight new jobs. All five studies
missed at least one of their acceptance criteria.

[Explore the data offline](decisions/README.md) · [Open the HTML file](decisions/Workload-Evidence.html)
· [Reproduce the studies](unseen/REPRODUCE.md) · [Release record](release.json)
· [Publication history](timeline.json)

## What does a field predict?

Suppose one change reduces the number of network statistics a kernel
has to format and a second change makes the formatter cheaper. Adding
the savings measured for each change alone counts some of the same
work twice. A database transaction and a monitoring tool may also use
the formatter at very different rates.

In this experiment an **execution field** is a measured table of how
often each reference workload enters selected parts of the kernel,
together with a model of how edits affect that work. The build record
identifies the binary, its code section and the edits. A profile on
the reference kernel tells us which functions the workload reached.
Separate runs supply instruction counts. A binary alone cannot supply
the workload distribution.

For a job $j$, let $B_j$ be its reference kernel instruction count,
$H_{je}$ the number of entries at event $e$, and $z_c$ one if all
edits required for term $c$ are present, zero otherwise. The original
forecast of percentage change has the form

$$
\widehat{y}_j = \frac{100}{B_j}\sum_c z_c H_{j,e(c)} \beta_c .
$$

The learned rate $\beta_c$ has units of instructions per event.
Some terms require multiple edits, which allows the model to represent
overlap. The [original derivation](unseen/METHODS.md) specifies the
14 terms. Later studies updated the rates, estimated residuals or
combined forecasts. A [separate field calculus](FIELD_CALCULUS.md)
studies how perturbations propagate through more general graphs.
The results below test the specific workload models in each protocol.

## What we built and measured

The experiments used conventional x86-64 Linux builds and isolated QEMU
TCG guests on one host. The [direct executable writer](../binary-first/INNOVATIONS.md)
is a separate experiment. No experimental kernel was installed on the host.

| Study and test population | Images | Evaluation guests | Changed vs. control comparisons | Primary score |
|---|---:|---:|---:|---|
| [6.12.123 and 6.12.122](unseen/README.md) · unseen edit combinations | 50 | 444 | 348 | 240 standard comparisons |
| [6.12.100](transport/README.md) · earlier release | 31 | 192 | 144 | 72 new standard comparisons |
| [6.12.124](forward/README.md) · 38 remaining combinations | 39 | 268 | 206 | Equal weight for four suites |
| [6.14.11](crossseries/README.md) · new series | 14 | 192 | 144 | Equal weight for four suites |
| [6.13.12](workloads/README.md) · new series and new jobs | 13 | 80 | 60 | Equal weight for eight jobs |
| **Total** | **147** | **1,176** | **902** | Endpoints differ by study |

The images have 147 distinct executable sections. Six are unmodified
references. The other 141 apply combinations of seven performance
edits. The historical and new cohorts together cover a grid of 96
combinations, including the unmodified choice. Each release covers a
subset. The archive also contains 1,323 module identity records.

The [image restoration code](unseen/images.py) compares the expanded
payloads and stores binary differences. The 147 boot images total
2,115,550,720 bytes. Their differences occupy 327,394,700 bytes. With
the 14,419,456-byte [base image](../kernel-system/builds/base/bzImage),
that is **341,814,156 bytes, or 83.84% less image data**. Restoring
each image reproduced its recorded digest. The comparison excludes
metadata, Git storage overhead, source archives, modules and logs. It
does not measure network traffic or total checkout size.

The 902 candidate runs share 274 controls. They produced 20,122 paired
job observations across 57 job definitions, or 25,896 measured job
intervals including the controls. Examples include kernel module
compilation, Git, Nginx, PostgreSQL 17, Node Exporter, SQLite and Redis.
Real applications ran on fixed inputs under emulation. The endpoint is
guest instruction count. It cannot tell us elapsed time, energy or
service latency on a physical machine.

Another 294 guests checked KUnit and two-vCPU memory and swap behavior,
80 supplied calibration data, 52 supplied other setup measurements and
32 tested the reader on fresh runs. That makes **1,634 accepted guest
runs** in the main record. Five additional rejected attempts remain
archived. The separate counter and boot diagnostics below add 16 and
60 guests respectively outside that count.

## Where the models improved

We computed mean absolute error (MAE) between forecast and observed
percentage change. A positive gain means the model reduced error. All
values except the relative column are in **percentage points**.
Each row compares two forecasts on the same measurements. A 75.9%
reduction in error says nothing about a 75.9% reduction in kernel work.

| Linux and model | Compared with | Model MAE | Other MAE | Gain | Relative | Adjusted interval for gain |
|---|---|---:|---:|---:|---:|---:|
| 6.12.123 and .122 field | Sum of separate effects | 0.076849 | 0.109666 | +0.032817 | +29.92% | +0.018841 to +0.046532 |
| 6.12.100 updated | Original field | 0.071117 | 0.071091 | −0.000026 | −0.04% | −0.006844 to +0.007013 |
| 6.12.100 updated | New reference profile | 0.071117 | 0.071168 | +0.000051 | +0.07% | −0.006790 to +0.007066 |
| 6.12.124 ensemble | New reference profile | 0.461048 | 0.481117 | +0.020069 | +4.17% | +0.008547 to +0.031337 |
| 6.12.124 ensemble | Updated field | 0.461048 | 0.478862 | +0.017814 | +3.72% | +0.006749 to +0.028767 |
| 6.14.11 initial | Previous learner refit | 0.692988 | 0.663777 | −0.029211 | −4.40% | −0.082791 to +0.027368 |
| 6.13.12 transfer | New reference profile | 0.370226 | 0.370226 | 0 | 0% | 0 to 0 |
| 6.13.12 transfer | Zero change | 0.370226 | 1.535223 | +1.164997 | +75.88% | +0.948527 to +1.384698 |

![Eight paired error comparisons and uncertainty intervals](decisions/results/contrasts.svg)

Four of eight adjusted intervals lie entirely above zero. The
[comparison plan](decisions/SYNTHESIS.md) specifies 80,000 paired
bootstrap draws, preserving all siblings of each shared control and
resampling within the design strata. Each interval uses the 99.375%
level to split a nominal 5% error allowance across eight comparisons.
These are approximate percentile intervals. Some strata have few
blocks. Repeated measurements share hardware and software. Later fits
use earlier outcomes, and the endpoints differ. We therefore keep the
five studies separate. The [CSV](decisions/results/contrasts.csv) also
gives unadjusted intervals and the range after dropping one control
block at a time.

### Does one measured build help on a new release?

On 6.14.11 we measured one calibration build on each suite with a fresh
control. The model then updated forecasts for 12 other builds. Both sets
of forecasts were published before those 12 were measured. MAE fell from
0.692988 to 0.573967 points, **17.2% lower**. The paired 95% interval
for the reduction was +0.0627 to +0.1716 points. Removing Node Exporter
reduced the mean gain from 0.1190 to 0.0072 points. The data could not
establish an advantage over simply copying the calibration error.
Node Exporter still had 1.951 points of error against a 0.50 ceiling.
See the [calibration study](crossseries/README.md) for its separate
criteria and secondary comparisons.

### How much depends on the workload mix?

On 6.13.12 the selected model beat the historical median by **73.05%**
overall. On applications without added system metric reads the two
errors were 0.4014 and 0.4044 points. With those reads the errors
were 0.3391 and 2.3427. The 32 model selection steps all chose the
original field with the new profile. The [job-level report](workloads/README.md)
includes the actual instruction counts for the largest miss and
shows how often individual increases recurred.

On the four 6.12 releases, removing monitoring and utility jobs
reduced the mean kernel instruction savings to between 0.29% and
0.44%. Including userspace in that reduced workload mix left 0.05%
to 0.08% savings. The [selection analysis](decisions/README.md)
shows the influence of ranking and workload choice separately. Every
candidate was measured, so the shortlist exercise gives no measured
wall-clock saving.

![Forecast errors across workload suites](decisions/results/forecast-error.svg)

[Chart of measured changes in guest kernel instructions](decisions/results/guest-work.svg)
· [All model scores](decisions/results/synthesis.json)

## What failed and what to trust

- Four [rejected attempts](unseen/ATTEMPTS.md) in the first study
  and one in the [second](transport/ATTEMPTS.md) kept their quality
  checks failed. Repeating a missing slot did not erase the rejection.
  After an RCU stall, the [separate 60-boot check](repeatability/README.md)
  saw no recurrence. Even assuming independent attempts, the 95% upper
  bound on the failure probability was 9.50% per image.
- Two counters agreed on all 212 intervals in a separate diagnostic.
  I made a line-ending error in the serial parser, so the registered
  combined check failed on all 16 guests. A [subsequent replay](measurement/RECONCILIATION.md)
  reconciled all 228 values. The failed results remain in the record.
- The 6.12.124 model's gains of 4.17% and 3.72% missed the required
  10%. A learner starting without the field prior had lower error.
  Node Exporter exceeded its error ceiling in all four studies where
  it was measured. On 6.13.12 the selected model exactly tied the
  original field.
- The [Linux 6.12 reader](shadow/README.md) abstained on all 188
  covered combinations of image and suite by default. In a separate
  exercise, 15 of 16 comparisons had at least one job with an error
  above 0.50 points. The research setting exposes predictions for
  inspection. It never authorizes deployment or skipping a test.

## Verify the record

Follow the [environment and restoration guide](unseen/REPRODUCE.md).
The history check requires the Git commits. The release replay reads
the saved measurements, refits the models and regenerates the reports
in memory. The separate archive check also verifies [upstream signatures](signatures/README.md),
reapplies the edits to temporary source files and restores the 147 images
from the exact recorded revision of the `artifacts` branch.

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python3 -B -m hyperscale.timeline --verify
python3 -B -m hyperscale.release verify
python3 -B -m hyperscale.release gate
```

The first two commands should succeed. **The last should exit 2**
because the studies missed their targets. That is the expected behavior
for this release. Keep the model in research use and confirm predictions
with the actual workload.
