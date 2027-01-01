# Does ranking save measurement work?

This is a prospective, secondary analysis of the two kernel cost studies.
It changes neither performance gate. No candidate measurements from the
two studies were available when this question and analysis were registered.

## A budget for performance experiments

An engineer can have a good error metric and still test the wrong build
first. For each release separately, rank the 24 new recipes on the
standard suite by predicted kernel instruction change, lowest first.
Exclude the six repeated recipe anchors in the 6.12.100 study.

Compare budgets of 1, 3, 6 and 24 candidates. For each cycle, keep that
cycle’s outcomes hidden during the following selection procedure.

1. Form the shortlist using the frozen forecasts, with uniform random
   tie resolution at the cutoff.
2. Pick the shortlisted candidate with the lowest average measured change
   in the **other** cycles. Break exact measurement ties by recipe name.
3. Evaluate that choice on the hidden cycle. Repeat for every cycle.
   Report the expected change, its difference from a uniform random
   shortlist and the gap to shortlisting all 24.

Compute the expectation over cutoff ties exactly by counting subsets.
For a tie involving $m$ candidates with $k$ remaining places, candidate
$j$ in order of measured selection preference (starting at one) wins
with probability

$$
\frac{\binom{m-j}{k-1}}{\binom{m}{k}}.
$$

An already included candidate with a better selection score takes
precedence. That candidate wins the remaining probability mass. A
uniform random shortlist is the special case in which all 24 forecast
values tie. The all-candidate policy still makes a noisy choice, so its
hidden-cycle result can be worse than a smaller shortlist.

All actual candidates will be evaluated in the lab. A budget here
counts distinct candidates requiring confirmation in a counterfactual
policy. It excludes reference setup, repeated guest runs, controls,
builds and validation. The analysis cannot claim that those executions
were saved in this study.

## Does a suite average hide regressions?

Use all 35 standard jobs and the registered workload groups. As a
composition stress test, also compute the ratio of sums over the 21 jobs
outside `monitor` and `utilities`. Report both guest kernel instructions
and the sum of kernel and user instructions. Count how often the sign
changes between these views at the level of a recipe and release.

Separately identify workload and recipe combinations for which the mean
measured kernel instruction increase exceeds 0.5 percentage points. Count
those for which the forecast predicted a decrease or zero. Publish the
largest such increases and all underlying workload means. The cutoff
is a screening convention. A flagged result may reflect measurement
variation. It is not a verified production regression. No finding here
can override the original quality or accuracy checks.
