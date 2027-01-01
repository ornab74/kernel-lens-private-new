# Learning a correction without counting one control four times

The [initial field](../unseen/METHODS.md) predicts a physical cost per
function entry. The [second fit](../transport/update.py) adjusts those
rates from standard measurements. The forward test has an additional
source of information. We have now specified how the completed
application, monitoring and database measurements can inform later
forecasts for the **same jobs**.

## What is measured

Let $B_{bj}$ denote the clean reference instruction count in block $b$
for job $j$, and $T_{bij}$ the count on its candidate $i$. Each response
is a percentage change. A negative value means fewer guest kernel
instructions.

$$
y_{bij}=100\frac{T_{bij}-B_{bj}}{B_{bj}}.
$$

The suite target applies this formula to the two sums over jobs.
A forecast uses previously known **stock** job weights
$w_{rj}=\bar B_{rj}/\sum_k\bar B_{rk}$ for release $r$. The weights
come from historical or setup guests. The actual evaluation control
does not exist when the prediction is locked.

## Why covariance matters

Suppose centered guest noise has the same variance for each subject.
To first order the difference from a control contains candidate noise
minus shared control noise. Two comparisons in the same block each have
variance $2\sigma^2$ and covariance $\sigma^2$. In a block of size $n_b$
the working precision matrix, up to the common scale, is

$$
W_b=(I+\mathbf{1}\mathbf{1}^T)^{-1}
= I-\frac{\mathbf{1}\mathbf{1}^T}{n_b+1}.
$$

For example, four candidates moving together under a low control
receive a weight of $1/5$ in the common direction. A contrast between
two of them retains its full weight. This model approximates the
shared denominator. It need not describe all sources of variation in
a guest. An ablation substitutes the identity matrix.

## Fitting each workload

Each row of $X$ contains seven edit indicators and two product terms.
Those products switch on only when the network counter change and a
particular formatter are present together. The original field has
fourteen event rates across those nine terms.
Let $F$ be the matrix of field predictions in job percentage units, $Y$
the measured job changes and $a$ either one or zero. A learner estimates
how much to correct its prior by solving

$$
\min_D \sum_b \left\| W_b^{1/2}
(Y_b-a F_b-X_b D)\right\|_F^2+
\lambda\left\|P^{1/2}D\right\|_F^2.
$$

$P$ has diagonal entries 1 on the seven main effects and 4 on both
products. A positive penalty makes the solution unique even when an edit
never varies within a training fold.

$$
\widehat D = (X^T W X+\lambda P)^{-1}X^T W (Y-aF).
$$

The code solves a linear system, with the two priors sharing the same
left side. A fixed-prior option sets $D=0$. When a fold has no eligible
rows, the positive penalty gives exactly that result for every option.
This occurs in one inner exporter fold of the diagnostic that excludes
6.12.100, as determined by the allocation alone. No control siblings are
returned to training to fill that gap.

## Which amount of correction?

Each fit has fourteen alternatives, ordered first by $a=1$ then $a=0$,
and within each prior by fixed prior, 128, 32, 8, 2, 0.5 and 0.125.
One validation fold withholds every occurrence of a memory subset and
every training observation sharing one of its references. Calculate
the suite MAE on the withheld subset only. Repeat for all eight subsets.

For each subset $g$, take the average of the **other** subset losses
for every alternative, and select the first minimum. Round fold losses
and the selection criterion to ten decimal places. This gives eight
votes per suite. The estimator averages those fitted alternatives after
refitting on all eligible observations. A diagnostic with fewer subsets
uses the same rule with one vote per available subset.

For new job forecasts, $x$ is the row of edit indicators, $f$ the
reprofiled prior, and $G$ the number of votes. The job vector is

$$
\widehat y = \frac{1}{G}\sum_{g=1}^G
\left(a_g f+x\widehat D_g\right),
\qquad
\widehat y_{\mathrm{suite}}=\sum_j w_{rj}\widehat y_j.
$$

Choosing among models on the same folds can still overfit. The fold
scores are tuning data. The entire 6.12.124 cohort supplies the test.
All source comparisons can affect the new fit, including the modified
external jobs unavailable to the first two learners. The differences
against those older learners therefore include the value of additional
data. The independently tuned zero-prior and field-only ablations help
separate those contributions.

## Dependence and scope

The [plan](PLAN.md) gives all endpoints and thresholds. We condition
on the exact allocated grid, assess variation by resampling whole
blocks, and show the effects of deleting suites and reporting choices.
The historical residual bands use errors on omitted release comparisons.
Their calibration samples overlap in training and share code paths. A
90th percentile rank is a diagnostic target. Actual coverage under a
new release and new edit sets has to be measured.

The forward model is specific to these four workload definitions. It
does not infer arbitrary behavior from executable bytes. It needs known
edits, valid reference profiles and the same jobs, and it has no
authority to approve a kernel.
