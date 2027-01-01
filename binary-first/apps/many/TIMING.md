# Batched creation schedule

Run four warm-up and 32 measured rounds on one pinned CPU and executable
tmpfs. Use sizes 1, 16, 64 and 256. Each 256-prompt block occurs twice in
the measured full batches. Smaller batches draw from the same blocks
with a rotating offset. Randomize the order of sizes and methods. All
input, expected files, weights and timing code are fixed in the manifest
before timing. No other lab CPU-intensive process will run at the same time.

Measure wall time from having contiguous prompt bytes and an already
verified writer path to receiving the entire concatenated output in
memory. Compare single writer launches, one full-matrix batch and one
specialized batch. Time the Python encoder with already parsed requests
and copying an in-memory buffer separately. These two controls have
no process launch and need no prompt recognition. Include in caller
time the Python subprocess setup and collection of stdout and stderr.

Also time end to end through independent recognition of every file, matching
its decoded behavior back to the prompt, and writing individual mode-0700
executables and a JSON manifest to a new, private directory. No disk sync,
C reconstruction, execution or cleanup is charged to either timing. After
each trial check the exact stream, manifest and all individual files against
the prepublished SHA-256 identities. Fail if any check differs.

Summarize median nanoseconds per batch, throughput from the median, and
paired baseline-over-specialized ratios. For each size and stage take a
20,000-resample circular bootstrap of the median ratio, blocks of four
rounds, seed 1467. The intervals describe the host run, not a population
of Linux applications. Include slower results. Keep the full-matrix versus
specialized comparison separate from the effect of amortizing startup.
