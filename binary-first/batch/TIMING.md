# Separate the time to create a program from the time to check it

The [previous results](../lanes/README.md) include process launch and
file validation. The batch writer now fuses the trained models, avoids
an intermediate program and groups requests. This experiment isolates
**grouping** by holding the fused executable and output semantics fixed.
It also includes the previous pipeline and a warm direct library for
context. The correctness checks are separate.

## Inputs and controls

Take all 8,192 additional prompts in the [correctness plan](PLAN.md).
Keep 32 nonoverlapping groups of 256 in generation order. A trial
creates all 256 independent Linux x86-64 executables in a group, then
checks them individually. Each group receives five approaches in five
rounds, independently hash-shuffled by group and method. Before the timed
observations, exercise every approach on a separate familiar group of
256 requests. No results from warm-up enter the estimates.

| Approach | Input scope | Native writer launches per group |
|---|---|---:|
| Original | Launch the scalar and vector writers in a pipe for every prompt | 512 |
| One | One prompt per call to the fused archive writer | 256 |
| Sixteen | Sixteen prompts per call to the same archive writer | 16 |
| All | One call with all 256 prompts | 1 |
| Resident | Use the same fused model in a resident Python process | 0 |

No method may use a cache of desired programs. Input is a list of
already available ASCII prompts. Source preparation, training, installing
the writer, randomization and building the independent expectations
are outside the clock. Use one pinned logical CPU on Linux x86-64 with
no QEMU system guests. Use an executable memory-backed directory.

## Two primary endpoints

1. **Creation** starts before feeding the list to each approach. Count
   process launches, pipes, receiving output, exit and the work of
   dividing any archive into 256 individual executable byte strings in
   memory. The original and resident methods need no archive. Do not
   include a disk write or execution here.
2. **Through verification** includes creation. Validate the canonical
   archive headers, filenames, permissions, lengths and padding where
   applicable. Require the exact expected program, read back and check
   its instructions and response, save each file with executable
   permissions, read it back, launch it once on a 256-level ramp and
   15 extra bytes and inspect every output. Exclude cleanup and reporting.
   No parallel launches for these tests. Confirm all five methods
   return identical files. A mismatch stops the trial.

For each endpoint, the primary ratio is time for **One** divided by
time for **All** within a group and round. Take the median across the
five rounds, then across 32 groups. Use the same 40,000 resamples of
whole groups for both percentile intervals. Use tail probability
0.05 / (2 × 2). Require a lower bound above 10 for a substantial
creation advantage and above 1.10 for a substantial advantage through
verification. Report results even when either threshold fails.

Give raw times, median per-program costs, throughput and descriptive
paired ratios for every other approach. Comparisons to the original
pipeline combine process count, archive overhead, model fusion and
the host coordinator. They cannot identify a learning effect. All
intervals are conditional on this host and implementation. Consecutive
groups can share similar programs. The experiment has no independent
second host, disk durability, network or GUI startup measurement.
