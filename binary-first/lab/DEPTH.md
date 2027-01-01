# Can a four-step decoder help with five-step programs?

This is a second transfer test. The earlier
[backward result](results/backward.json) motivated it. Freeze the
network and dictionary from the first experiment without another fit.
The four-position network literally cannot emit any of the new answers
on its own. Its only role here is prioritizing prefixes.

Draw five native fragments from the same 30 choices, using bytes
below 240 from consecutive SHA-256 digests of `proof-depth-v1/`
followed by decimal integers from zero. Use the first five accepted
bytes of each digest, each reduced modulo 30. Keep the first 4,096
distinct full responses absent from the **entire** catalogue through
four fragments. This samples compositions conditionally on new behavior.
It is not uniform over distinct functions. Construct the target list
only after this plan and the evaluation code have been published.

Keep the two-step prefix catalogue. Increase the suffix catalogue to
three steps. The original short-code order and the frozen neural prefix
ranking use the same suffix search and counterexample checks. Include
one additional deterministic comparator. It prefers prefixes with the
fewest extra output transitions beyond those required by the requested
response, then short code. All solvers have to recover the exact table.

The primary outcome is the mean number of completed programs checked,
including the successful proposal, per target. Report the median, 95th
percentile and maximum as well. Test the claim that the neural order
reduces this mean relative to **both** alternatives. Count wins, ties
and losses and give paired 95% bootstrap intervals for each difference
in means from 10,000 resamples of the 4,096 whole functions. Relations
among functions make these conditional summaries. They cannot prove
broader generalization. Keep this comparison separate from elapsed
speed measurements.

Emit a separate scalar x86-64 Linux executable for each neural-guided
solution. Check all pixel values, two full buffers and a final partial
buffer per task. Report every miss and stop if the emitted code
disagrees with its declared response. Accept no table fallback in this
experiment.
