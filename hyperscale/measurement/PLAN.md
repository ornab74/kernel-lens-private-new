# How much does an unchanged kernel vary?

This is a supplementary measurement check, registered after the first
[rejection](../unseen/ATTEMPTS.md) and before scoring. It covers the
evaluation guests in all five Linux releases, including every shared
reference. It does not alter the acceptance rule, tune a forecast or
discard measurements. Setup, calibration, correctness and monitor
guests have distinct roles and are excluded from these summaries.

## Test the instrument

Read each guest’s serial results and counter CSV independently of the
stored trial summary. Match the explicit ordered jobs and the binding
to the evaluation receipt. For each interval let $U$ and $K$ be the
two instruction counts and $T$ the virtual duration in nanoseconds.
The measurement clock is set to two virtual nanoseconds per instruction.
Report the tightest observed slack under the existing rule

$$
2(U+K) \leq 1.01T + 10^6 .
$$

The clock can also advance when the guest idles. A large positive
slack is not evidence that the counter is missing work. Recheck the
original control and minimum application size limits. Two archived
[control](../../kernel-system/rejected/marker-intervals-01/README.md)
[failures](../../kernel-system/rejected/formatter-g05-marker-01/README.md)
must trigger the size and time checks. They are historical examples of
misaligned intervals. The missing counter stream of the first rejected
new guest precludes the same diagnosis.

Within each release, suite and job, compare the userspace instruction
count to its median over all accepted guests in that cell. Report the
most extreme factor in either direction. List every case greater than
fourfold for review. This wide, descriptive threshold is meant to
surface a possible misalignment. Userspace work can change, and a
plausible interval can still be incorrect.

## Compare unmodified references

Each suite and cycle includes at least two new unmodified guests run
on the same Linux release. For each ordered pair of distinct references
$a,b$ from that cycle, compute

$$
d_{ab}=100\left|\frac{R_a}{R_b}-1\right|,
\qquad R_a=\sum_{j}K_{aj}.
$$

Exclude the tiny initial control job from the sum. Report the mean,
median, 95th percentile and maximum by release and suite. Also compare
every pair of repeated measurements of each changed build across
cycles, without reusing the shared reference as part of these totals.
These quantities measure within-cycle reference dispersion and
between-cycle variation of changed images, respectively. Each unordered
pair contributes both denominator choices. The ratios are dependent.
Their counts are not counts of independent experiments.

For comparison report the absolute paired change of the **actual**
candidate versus its assigned reference. The reference values do not
establish an irreducible model-error floor. They show the scale of
variation one can observe when the image itself is held fixed. All
results describe the same lab and emulated environment.
