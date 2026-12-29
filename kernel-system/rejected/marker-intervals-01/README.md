# Excluded pair in the extra application panel

The first measurement of pair 2 for `locality` had an invalid control on its `base` side. That boot charged 2,655,450,776 kernel and 3,031,078,511 userspace events to a BusyBox true invocation with a recorded guest interval of 2,140,160 virtual nanoseconds. This is incompatible with the configured instruction clock. The following seven userspace intervals were each approximately 215,000 events, consistent with measuring gaps between jobs. The exact cause of the misplaced measurement boundary is unknown.

Both sides of this pair were moved here before the external evaluation or update. Neither result contributes to a score, median, forecast, training or accepted-boot count. The forecast had already been saved. A replacement pair uses the same images, guest, programs and counter implementation. Its observations are under `logs/applications/locality/p02-base` and `p02-locality` in the active project.

The original runner checked marker quantities, order and successful exits. Following this event the analysis added a control-size check, a minimum application work check and an upper instruction-volume check against the guest interval. All earlier accepted measurements were checked again. The thresholds are specific to this panel. They do not compare relative kernel performance. See `tools/run.py`, `tools/boundaries.py` and `results/interval-checks.csv`.

The original serial output, counters and trial records from both sides are preserved here with their own hashes. Rejection shows a counting failure. The application output checks themselves completed.
