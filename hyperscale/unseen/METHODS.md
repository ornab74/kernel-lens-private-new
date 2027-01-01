# Predicting the cost of a change before running its kernel

Consider a maintainer who knows the cost of two separate edits. One
changes how networking counters are reported. The other changes how an
integer is formatted. Adding the measured savings could be wrong even if
both measurements were perfect. The first edit might change how much work
the formatter does. And the result for an HTTP server may differ from
the result for a system monitor that reads thousands of counters.

This is the question the execution field has to answer. A useful forecast
has to depend on which changes are present together and which pieces of
code the workload actually uses. Its predictions must be testable in
physical units.

## From a binary to a measured field

For a particular reference image, the central table contains the number
of entries at each function during each workload. A companion table
contains the count of guest kernel instructions in a separate run of
the same workload. The profiler changes execution, so its own instruction
count would be a poor response variable.

The boot image provides its build identity and executable bytes. For the
original reference, compiler and linker records link observed function
names to source files. The profile data come from running the reference.
A boot image alone does not tell us how many requests will arrive, what
the data look like or how much time a service spends waiting on I/O.

On this Linux version an ftrace label can be truncated to 30 characters.
An ambiguous prefix cannot identify a specific function. The feature
code checks each anchor against the available functions, original
compiler index and expected source file. The transfer reference uses
unique profile names and a pinned source tree. It does not assume a
compiler index from a different release is valid.

| Exposure | Reference function | Use in the model |
|---|---|---|
| Network reports | `netstat_seq_show` | Report cost and formatter interaction |
| Protocol reports | `snmp_seq_show` | Separate cost and interaction |
| Decimal wrapper | `seq_put_decimal_ull` | Formatter effect on wrapped calls |
| Remaining width calls | `seq_put_decimal_ull_width` | Width entries less wrapper entries |
| Page accounting | `smaps_page_accumulate` | Mapping report work |
| File page lookup | `next_uptodate_folio` | File mapping work |
| Swap cache | `free_swap_cache` | Batch handling |
| Normal page lookup | `vm_normal_page` | Entries less page accounting, floored at zero |

The last subtraction is an engineering approximation to the subset of
sites affected by the change. An entry count is not a full execution
trace. There is no unique inference of branch paths, cache misses or
memory state from these totals. They provide a small measured basis on
which to test a specific model.

## Units and conditional effects

Let $H_{je}$ denote a reference entry count for workload $j$ and event
$e$. Let $z_k$ be one when a candidate includes edit $k$ and zero
otherwise. A channel $c$ has an event $e(c)$ and a set $G_c$ of edits
required to activate it. The signed rate $\beta_c$ has units of guest
kernel instructions per reference entry.

$$
a_c(z) = \prod_{k\in G_c} z_k
$$

$$
\widehat{\Delta}_j(z)
= \sum_c H_{j,e(c)}\,\beta_c\,a_c(z).
$$

Ten channels describe individual changes. Four describe the combination
of each of two formatters with each of two types of network report. The
feature map is nonlinear in edit membership and linear in the unknown
rates. This small basis deliberately omits most interactions. The new
memory combinations test whether that simplification holds.

For example, suppose a reference makes 100 report calls. A hypothetical
standalone change saves 20 instructions per call. A second change adds
five instructions per call. When both are enabled an extra interaction
saves three per call. The model predicts a change of
$100(-20+5-3)=-1800$ instructions. The same rates imply no contribution
for a job that never enters that report. This example illustrates units.
All empirical estimates in the study come from the recorded kernels.

The field is a directed graph of component indicators, signed rate
channels, workload effects and a suite total. For a propagation matrix
$A$ and an input vector $b$, the forward and reverse systems are

$$
(I-A)x=b,\qquad (I-A)^T q=w.
$$

The scalar $w^Tx=q^Tb$ can be evaluated by either route. The implementation
checks that equality using exact rational arithmetic. Here the graph
is acyclic, so only finitely many terms of the path sum contribute.
The [general solver](../field_response.py) also handles its documented
class of feedback graphs. This particular experiment does not establish
that arbitrary kernel dynamics are linear or stable.

A change to a discrete edit toggles every applicable interaction. For an
absent edit $k$, its additional effect in the current context is

$$
\widehat{\Delta}_j(z+e_k)-\widehat{\Delta}_j(z)
=\sum_{c:\,k\in G_c} H_{j,e(c)}\,\beta_c
\prod_{i\in G_c\setminus\{k\}} z_i.
$$

Consequently a reverse contribution at a given context need not equal
the effect of testing that edit alone. Agreement of the two numerical
solvers establishes internal consistency. Predictive validity still
requires real held-out runs.

## Estimation before the first candidate

For the standard workload panel, each training build $i$ has $n_i$
repetitions. Let $Y_{ijr}$ be its measured count in repetition $r$.
The regression fits a workload intercept $\alpha_j$ and a shared set of
rates. It uses only the allowed historical images and the extra
calibration runs. Define $X_{ijc}=H_{j,e(c)}a_c(z_i)$.

The pooled within-build variance for a job uses residuals relative to
each training build's mean. A noise floor keeps an almost deterministic
small workload from dominating the fit.

$$
s_j^2 =
\frac{\sum_{i,r}(Y_{ijr}-\bar Y_{ij})^2}{\sum_i(n_i-1)},
\qquad
v_j=\max\left(s_j^2,(\bar Y_{0j}/2000)^2,1000^2\right).
$$

After centering each feature within a workload, define
$d_c=\sum_{i,j} n_i(X_{ijc}-\bar X_{jc})^2/v_j$. The fit minimizes

$$
\sum_{i,j,r}
\frac{\left(Y_{ijr}-\alpha_j-\sum_c X_{ijc}\beta_c\right)^2}{v_j}
\;+\;\sum_c \lambda_c d_c \beta_c^2.
$$

The regularization factors are 0.002 for main effects and 0.02 for
interactions. Feature scaling makes the penalty comparable across rare
and frequent events. The implementation eliminates the job intercepts
by weighted centering and solves the small system with 44 decimal digits
of precision. It rounds rates once to millionths of an instruction per
entry. A second implementation fits explicit intercepts and additional
penalty rows using singular value decomposition of a rectangular matrix.

Regularization produces a stable estimate in directions poorly measured
by the data. It cannot turn an observational coefficient into a causal
constant. In particular, the original joint training examples include
`smaps` as well as the network and formatter edits. An unmodeled three-way
interaction could appear as a change in a two-way rate. The new designs
intentionally vary those co-occurrences.

## What an error means

The predicted percentage change divides the sum of the forecast effects
by the sum of the **training reference means** for the target panel.
Evaluation uses the assigned fresh reference for each block. Those
denominators are different by design.

$$
\hat y_i = 100\frac{\sum_j\widehat{\Delta}_j(z_i)}{\sum_j\bar Y_{0j}},
\qquad
y_i=100\left(\frac{\sum_j T_{ij}}{\sum_j B_{ij}}-1\right).
$$

The loss $|\hat y_i-y_i|$ is in percentage points. A prediction of a
1.2% reduction and a measured 1.0% reduction differ by 0.2 points.
A lower error indicates a better forecast. It does not imply that the
kernel ran faster. A large suite can also hide offsetting job errors,
so the scorer records each job and the upper tail of suite errors.

| Comparator | Information available before measurement |
|---|---|
| Zero | Forecast no change |
| Historical | Median suite change across the nine historical treatment means |
| Nearest | Average response of all recipes tied for the fewest different edits |
| Sum | Add the measured standalone effects of the active edits |
| Joint | Adjust the sum using measured joint effects less those edits' standalone effects |
| Exposure | Fit ten event channels on the individual treatments and reference |
| Field | Fit fourteen channels including four joint terms |

The empirical controls transport a training-suite percentage to external
panels with no modified-build training data. Both event models use
panel-specific reference exposures. A win there can reflect the
additional reference information or the modeling assumption, or both.
The exposure comparison changes training support as well as the terms.
It cannot isolate the effect of adding four parameters alone.

## Why resample whole blocks?

Four observations sharing a reference inherit the same denominator
error. Treating those as four independent controls can make the apparent
precision misleading. The registered bootstrap draws six whole blocks
with replacement within each release and cycle. Each draw preserves the
four candidate results for its reference. The gain is the mean reduction
in absolute error on the same observations. Positive values favor the
field. The reported interval takes ranks 250 and 9,750 of 10,000 draws.

Separate results show what happens after omitting a release, a cycle
within a release or a recipe across all releases. The resampling interval
conditions on these workloads and the chosen grid. It does not include
the uncertainty of fitting an entirely new model on an unrelated project.
See the [historical band protocol](UNCERTAINTY.md) for a different
question about uncertainty on individual trials.
