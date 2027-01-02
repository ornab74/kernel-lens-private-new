# Constrained writer and end-to-end batch creation

In the [functional guest study](../boot/PLAN.md) the high-address
instruction share across the eight creation intervals was about
98.38% (median over six releases). This includes fork, descriptor
setup, exec, kernel I/O and process teardown. This observation motivates
a final paired test. It cannot say which of those costs can be saved.

## Subject

Predict up to 256 separate files with one native invocation of the
current six-output table model. Keep **all** coefficient matrices
and the predicted worker code. Apply the same 15-instruction seccomp
policy to the new batch writer before reading its first prompt.
Exercise it with ordinary inputs and require no output for a malformed
batch. Check all 4,608 registered files, C references and results.
The per-file readback must recover the same prompt and source and
refuse all unexpected formats before the Python exporter starts
writing. The original batch experiment remains unchanged.

## Paired measurement

Sample 48 prompts per original output and 32 per new output with
seed 1928431, shuffle once and hold this identical 256-request job
fixed across arms. Use the same hardened writer in each arm at group
sizes 1, 16 and 256. Put the same prompt bytes into temporary request
files, launch one process per group, append its predicted output to a
single stream and check length and exit status. In a second interval
read back that stream, validate **every file** by its published digest
and save the individual programs. Include file creation, close and
conversion to executable mode. Use fresh output files in each arm.
Record total generation and checked export separately. Cleanup after
each arm is outside the timer. Neither interval executes the workers
or compiles recovered C.

Use one-vCPU QEMU with the same six releases as the previous study.
One boot per release covers all six permutations of the three group
sizes, with empty initial and final controls. Rotate schedule order
across releases. Use an independent native Linux host run with one
pinned CPU, executable tmpfs, six warm-up and 36 retained rounds,
balanced permutations, no concurrent experiment. Preserve the transcript,
per-interval counts, host observations, and the initial inventory.
Record the schedule and all workload hashes before the measured run.
The optional excluded pilot uses the older base image.

Compare groups of 16 and 256 against size one. Compute percentage
change as 100 times candidate divided by baseline minus 100. Use
paired sums of the two intervals for checked export. Report per-release
median changes in kernel and combined guest instructions and the median
across the releases. Report paired native time changes with 95% circular
block intervals using six-round blocks, 20,000 draws and seed 102143.
The primary endpoint is checked export at 256 versus 1. Claim a local
improvement only if every release's median kernel change is negative and
the upper endpoint of the host interval is negative. No claim about
Linux performance in general follows from this workload.
