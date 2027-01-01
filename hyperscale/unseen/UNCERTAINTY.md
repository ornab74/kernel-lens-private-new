# Prospective uncertainty diagnostic

This supplements the [locked experiment](PLAN.md). It leaves the seven
point forecasts, primary endpoint and decision rules unchanged. It uses
only the standard suite. There are no modified external training runs
from which to estimate comparable residuals for other suites.

## Procedure before candidate measurement

Hold out one complete calibration cycle at a time. Each contains three
blocks of one historical reference and three individual or composite edits.
Fit a fresh model with all three blocks removed. Keep the original
historical observations, including earlier runs of those edits. Compute
the absolute difference between each held-out paired percentage change
and the fold-specific forecast. Retain the largest absolute difference
among the three edits sharing a control. This gives 18 block maxima from
six fits. Sort them and take order statistics 16 and 18 as two proposed
half-widths. These are the ranks obtained by rounding up 19 times 0.8
and 0.9, respectively.

Apply both widths to every standard field forecast. A trial falls inside
its band if its absolute error is at most the width. A block is covered
only when **all four** candidates are covered. Report both fractions,
the full width, the mean interval score, and how often an interval lies
entirely on one side of zero. A wrong sign includes predicting a strict
direction when the measured change is exactly zero. If a band touches
zero, withhold a direction. Count abstentions explicitly. Repeat the
assessment for each release. Keep these results even if the bands miss.

For half-width $w$, absolute error $e$ and target miss fraction $\alpha$,
the interval score penalizes both width and overshoot.

$$
S = 2w + \frac{2}{\alpha}\max(0, e-w).
$$

Lower scores are preferable at a given target. The numbers 0.8 and 0.9
specify order statistics, **not coverage guarantees**. Training identities
recur, the fold fits overlap, neighboring releases share code, and the
evaluation block has an extra candidate. The forecast problem also changes
from a repeated edit to a previously unseen combination. These differences
make an exchangeability assumption untenable. The bands measure how well
a historical noise allowance transfers. They cannot authorize a change.

The independent solver in [audit.py](audit.py) checks the point estimates
and numerical gate. It does not cross-validate this supplementary procedure.
