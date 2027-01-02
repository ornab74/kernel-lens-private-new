# Host schedule for the third table writer

Use all 21 previous workflows including the 16 primary prompts,
five other workloads (two original reports, two extra reports and
the large replay) and 10 additional reports. The new inputs are
a projection of the whole archived `broadbase` x86-64 kernel symbol
index and the earlier local HTTP transaction table. The extra
reports include both streaming output and reduction, two different
numeric columns, histograms with many buckets and histograms with
only a handful. The input streams may overlap older symbols. They
do not represent independent kernel builds.

1. For every job check direct bytes, worker policy, recovered C,
   exit status and output. On the 25 common-language cases, require
   identical source content across versions except the provenance
   comment. Compare both direct workers, GCC at `-O2`, GCC at
   `-O3 -march=native` and TinyCC. The six aggregate jobs have only
   the new worker and the three C implementations.
2. Repeat on one pinned CPU with executable memory-backed storage,
   three warm-up rounds and 24 retained rounds. Shuffle cases and
   then implementations each round using seed 317851. As in the
   prior study include launch, execution and file I/O. Verify
   every observed answer outside the timer. Collect only after the
   compiler verification jobs have finished.
3. Report the median of the paired baseline time divided by candidate
   time over rounds per job. Summarize each cohort using the median
   of the job ratios and number of wins. The primary comparison is
   the new worker against the second on the 16 original prompts.
   Calculate the same statistic for every round-block bootstrap
   resample using common indices across jobs. Require a lower 95%
   endpoint above one to conclude a local improvement for the
   primary comparison. Use 20,000 resamples of four-round circular
   blocks and seed 69522.
4. Also report the paired ratio of **summed** elapsed times for each
   cohort and baseline within each round. Only include jobs where
   both methods run. Report all losses. Large improvements on one
   job and losses on another could affect these two metrics differently.
   The additional GCC optimization level tests sensitivity to flags.
   The fast reader and the C reference can still use different algorithms.
