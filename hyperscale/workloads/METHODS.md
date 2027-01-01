# Sharing a correction between jobs that have never run together

The earlier [cross-series learner](../crossseries/METHODS.md) can carry
a correction learned for a particular job to another Linux release.
There is no such coefficient for a completely new workload. Here we
share **one set of rates across jobs**. A combination of code changes
activates specific channels. The function-entry counts of the new
reference determine how much each channel can contribute.

For a source guest comparison $i$ and job $j$, write $B_j$ for the
reference mean kernel count used by the corresponding forecast and
$H_{je}$ for its reference entry count. Retain the same policy as
the original study on 6.12.122, which used the 6.12.123 reference.
The paired outcome uses the actual block reference, held separately.
Use all fourteen [event channels](../unseen/METHODS.md). Write $z_{ic}$
for the product of edit indicators needed by channel $c$. Define

$$
d_{jc} = 100 H_{j,e(c)} / B_j,\qquad
f_{ij}=\sum_c z_{ic} d_{jc}\beta_c.
$$

The rates $\beta_c$ are frozen at the original historical values. Fit
corrections with prior $p=0$ or $1$, starting either from zero or from
$f$. Normalize each density by its root mean square over all rows of
the training fold, before applying the indicators. Set the scale to
one if that channel is altogether absent. For $u_{jc}=d_{jc}/s_c$,
consider two maps. The first uses $z_{ic}u_{jc}$. The second appends
$z_{ic}u_{jc}/(1+u_{jc})$. This bounded second term permits the slope
to vary with entry density while still predicting no effect from
unexposed code.

On the resulting matrix $X$ fit a shared residual model

$$
\hat y=p f + X\theta,\qquad
\hat\theta=(X^T W X+\lambda D)^{-1}X^TW(y-p f).
$$

Use the inverse shared-control covariance for each job and control
block $b$ of $m_b$ comparisons. If $n_j$ is the source row count for
job $j$, take

$$
W_{bj}=\frac{1}{n_j}
\left(I-\frac{\mathbf{1}\mathbf{1}^T}{m_b+1}\right).
$$

This equalizes aggregate job weight before the correlation adjustment.
It is a working covariance. The eight jobs in an evaluation guest
still travel together during resampling. Use a diagonal penalty of one
for main effects and four for edit products, doubled for the bounded
basis. Consider $\lambda$ equal to 0.01, 0.1, 1 and 10. Include the
unchanged prior for each choice of $p$. This gives 18 alternatives.

## Selection and checking

Withhold one source family at a time across all builds and releases.
Use the nine registered standard job groups and each of the three
additional suites as a family. Each row of the **correction fit** belongs
to one of these twelve holdouts. Other jobs from a guest can still
contribute, and the fixed historical prior saw the original standard
jobs. These tuning errors have no standing as independent validation.
No job from 6.13.12 participates in selection.

Compute held-out absolute errors on the same observations for each
job. Average across its rows, then across jobs. Grow an equal-weight
average of 32 votes with replacement. At each step select the addition
that minimizes the loss of the running average. Round selection loss to
ten decimals. Resolve ties by preferring the field prior, unadjusted
first, then the linear basis, then stronger regularization within a
basis. Refit the 18 alternatives on all source comparisons. Reproduce
the fits with an independent augmented least squares calculation before
accepting the forecasts.

For every new job, evaluate the selected average, the unaltered event
field, its main-effect-only counterpart, zero change and the historical
standard median carried unchanged to every job. Also report the same
voting exercise restricted to zero priors to test how much the historical
rates add. Sum changes with reference instruction weights for the suite.
Keep all per-channel contributions so a reader can see which terms
contribute and verify conservation from jobs to aggregate. Inspect
extrapolation by comparing each density with the largest value seen in
the training set. Never remove such a case from the score.
