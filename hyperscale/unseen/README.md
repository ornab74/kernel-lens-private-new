# Forecasting a Linux build before its first workload run

The [earlier experiment](../linux_field/README.md) predicted a repeat run
of an image with previous measurements. Here the candidate itself has no
history. The model starts with a profile of a stock kernel, the list of
edits that went into a new build, and observations of **other builds**.
It predicts the percentage change in guest kernel instructions for each
workload and for the complete suite.

This is the first of five experiments. The [second study](../transport/PLAN.md)
asks whether a model updated from completed experiments can transfer to
an earlier Linux release and new combinations of edits. The
[third study](../forward/PLAN.md) holds back all remaining combinations
for the next patch release. A [fourth test](../crossseries/PLAN.md)
compares a cold forecast with an update from a single additional build
on Linux 6.14.11. The [fifth study](../workloads/PLAN.md) also changes
the application workflows on Linux 6.13.12.

## What was known before testing?

The [registered plan](PLAN.md) fixes the two releases, 24 combinations,
allocation, comparisons and decision thresholds. The [supplementary
protocol](UNCERTAINTY.md) covers intervals and abstention. See
[the derivation](METHODS.md) for the equations, units and limitations.

| Record | What it establishes |
|---|---|
| [Study registration](https://github.com/ornab74/kernel-lens-private-new/commit/e37c730) | The grid, block assignment and performance criteria |
| [Training lock](evidence/lock.json) | Source hashes, 144 training observations and assignment digests |
| [Model](evidence/model.json) | Event counts, instructions and signed rates |
| [Forecasts](evidence/forecasts.json) | Seven methods, individual workload changes and suite changes |
| [Historical bands](evidence/bands.json) | Residuals from six fits, each omitting a complete calibration cycle |
| [Forecast publication](https://github.com/ornab74/kernel-lens-private-new/commit/1e024a5) | Public checkpoint before either release’s candidate measurements |

The training observations comprise 63 archived standard runs, 9 archived
stock runs on other suites and 72 new calibration runs. Four separate
stock profiles provide the event counts. All training images run Linux
6.12.123. Neither candidate measurements nor modified external workload
results enter this fit.

The model gives identical forecasts to the same recipe on 6.12.122 and
6.12.123. This tests portability without profiling the second release.
The 24 standard forecasts range from 0.343% to 1.744% fewer kernel
instructions. The two historical error allowances have half-widths of
0.228 and 0.262 percentage points. These predictions do not establish
an improvement on a new kernel.

## How the evidence is collected

The [builder](build.py) uses the registered configuration, applies the
edits in an isolated tree, compiles the image and modules, and compares
the executable section with the just-linked ELF. No kernel is installed
on the host. The [collector](collect.py) matches the guest, firmware,
emulator and workload contracts, counts instructions in fresh virtual
machines and saves each trial without replacing a valid one.

Every candidate runs the 35 standard jobs. Six per release also run
14 jobs covering external module builds, Git, I/O, Nginx, thread scheduling,
Node Exporter and PostgreSQL 17. Each guest has its own disk snapshot.
Every comparison uses the reference from its preassigned block.

| Planned evaluation | Candidate measurements | Controls | Jobs per guest |
|---|---:|---:|---:|
| Standard | 240 | 60 | 35 |
| Applications | 36 | 12 | 7 |
| Node Exporter | 36 | 12 | 3 |
| PostgreSQL 17 | 36 | 12 | 4 |

The design calls for 444 evaluation guests plus 100 kernel unit and
two-CPU contract guests. The 11,172 evaluation intervals count repeated
workloads, including the references. There are 49 distinct jobs. The
study cannot establish generalization to untested software, hardware,
traffic distributions or arbitrary changes elsewhere in Linux.

## Reproduction and review

Start with the [reproduction guide](REPRODUCE.md). The [numerical
audit](audit.py) reads the raw counters and traces, fits a rectangular
least-squares problem and checks the predictions separately from the
field solver. It also checks the scores and decision after collection.
The [decision study](../decisions/PLAN.md) asks whether ranking changes
which build one would measure first and whether a lower suite total
conceals individual workload increases.

See the [offline reader guide](../shadow/README.md) for scope checks
and withdrawal. Only an exact image in a measured suite is eligible for
a lab forecast. A measurement is always required before making a decision.
