# Second worker comparison

Freeze the six new workflows in [DATA.md](DATA.md) and remeasure all
87 prior application workflows (exclude the 16 gate-only prompts).
There are two different questions.

1. Does the revision improve on the original directly predicted ELF?
   This is the primary comparison.
2. How does each revision do against the same recovered C algorithms
   compiled with GCC and TinyCC? These implementations can differ in
   algorithm and runtime. The old C reconstruction is the common
   behavioral reference, not an optimizing translation of the new loops.

For each prompt generate and verify both binaries, compare decoded
behavior and C source after removing only the provenance line, then
compile the C equivalent once per compiler. Test the same input and
expected output file with all four implementations. Use the same CPU
pinning, environment and executable tmpfs rule as the original host
experiment. Run two warm-ups and twelve measured rounds. Shuffle cases
and implementation order within each round. Time only application
execution, process launch and input/output file handling. Exclude the
answer comparison and any generation, compilation or cleanup. Save all
observations and require every response to match.

Use a paired median time ratio (baseline divided by revised, above 1 is
faster), first across rounds then across prompts. Report the 80 primary
old prompts by application, the five larger replays together and
separately, both prior awk reports and all six fresh workloads.
For the new six-workload bundle, additionally report the median of the
ratio of summed times in each round. Use a circular moving-block
bootstrap of the 12 paired total-time ratios with blocks of three rounds,
20,000 samples and seed 76229. Do not treat the fresh cases as many
independent installations.

Compare original versus revised applications on each of six reference
Linux kernels, one vCPU and eight boots per release. Use only the six
new workloads. Include process setup and teardown as in the first
[kernel experiment](../kernel/PLAN.md). Use the same privilege drop,
worker seccomp test, markers and output comparison and the same block
size within each pair. Rotate the first application and balance which
version is first. There are 12 measured intervals per boot plus two
controls. No changes to any kernel image.

Publish signed percentage changes for kernel, user and combined
instructions, negative indicating fewer. Sum over the six workloads
within each boot before computing the aggregate percentage. Report
the median over boots for each release, then the median of the six
release medians. Preserve slowdowns. The scoped improvement criterion
for the fresh bundle is a host ratio with lower bootstrap endpoint
above one and fewer total guest instructions on all six releases.
Keep the kernel-only change separate regardless of outcome. Retain
every observation and document any failed checks before a new schedule.
