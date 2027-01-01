# How much of one result should transfer?

The experiment compares a forecast made before any changed target
kernel is measured with a forecast that may use a single changed
build, measured once on each suite with fresh controls. A copy of
the calibration error is an intentionally simple comparator. It assumes
that every other build makes exactly the same forecasting mistake.

## Cold estimator

Use the nine edit indicators and products of the
[forward learner](../forward/METHODS.md). Let $x_{it}$ mark whether
term $t$ is active for build $i$. Let $b_{vjt}$ be the signed
percentage contribution of the term, if active, in reference release
$v$ and job $j$. It comes from the original event rates and the
corresponding stock counts. As before, use the 6.12.123 reference
for both initial releases. The other releases have separate references.
The uncorrected forecast is

$$
f_{ij}=\sum_t x_{it}b_{vjt}.
$$

Consider both edit indicators and indicators weighted by the amount
of work the reference performs. For the latter, $a_{vjt}$ is the sum
of the absolute values of the constituent event effects in percentage
points, before cancellation. The normalization uses only the releases
in that training fold.

$$
X_{ijt} = x_{it}\frac{a_{vjt}}{\max(10^{-6},\max_{u\in T} a_{ujt})}.
$$

An event with zero exposure has zero correction under this feature
map. The alternative map is simply $X_{ijt}=x_{it}$. Consider both
zero and field priors, denoted by $p=0,1$. Fit the residuals of each
job with a positive ridge penalty for each model.

$$
\hat y_{ij}=p f_{ij}+\sum_t X_{ijt}\theta_{jt}.
$$

For a block of $m$ rows with a common control, the precision matrix
is $I-\mathbf{1}\mathbf{1}^T/(m+1)$. Scale each release's precision
by $N/(|T| n_v)$ where $N$ and $n_v$ are the total and release row
counts in that training fold. This gives each release equal weight
before accounting for the correlation. Use penalties 0.125, 2 and 32,
with four times the penalty on products. Include both unadjusted priors.
These fourteen options are ordered by prior (zero first), unadjusted
first, then by map (indicators first) and decreasing penalty.

For each suite leave out one complete source release at a time. Retain
the original historical field and the stock profiles. Only comparison
rows are held out. Convert job predictions to a suite percentage
using the stock instruction weights. Select an average of 32 options
with replacement. At each step append the option minimizing the
mean of the four omitted-release MAEs of the running average. Break
ties after rounding loss to ten decimals by taking the earliest option.
Refit on all four source releases and use the same votes on the new
stock profile. The tuning score is descriptive. The primary test is
on a fifth release. The comparator runs the original forward voting
rule on the same expanded data, including all newly available memory
subsets, with the same omission of shared controls.

## One additional measured combination

Let $g_{it}$ be the stock-weighted suite mean of $x_{it}b_{vjt}$ on
the target release, and $a$ index the single calibration candidate.
Model a common random fractional change to each term with independent
zero-mean slopes of standard deviation $s=0.2$. This is a working
prior. The observed residual is the measured percentage change minus
the cold forecast. For each suite use two times the sample variance
of the three stock totals as percentages of their mean, floored at
$0.01^2$, for the paired noise variance $d$ in squared percentage
points.

$$
r_a = y_a-\hat y_a,\qquad
u_t=\frac{s^2g_{at}r_a}{d+s^2\sum_k g_{ak}^2}.
$$

$$
\hat y_{ij}^{+}=\hat y_{ij}+\sum_t x_{it}b_{vjt}u_t.
$$

This is the linear conditional mean under that covariance model.
An absent or unexposed term transmits nothing. The stock estimate
shrinks the adjustment when the calibration residual could plausibly
come from guest variation. The formula allows the update to do harm.
The prior scale is fixed, the noise estimate is based on just three
guests, and the model does not prove that any regression is shared.
We test that proposition on the twelve remaining builds.
