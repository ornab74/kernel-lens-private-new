# Propagating a change through an execution field

A change reaches an output twice. One route adds eight units and the other
removes three. Which answer should a review show?

- **8** is the size of the strongest individual route.
- **5** is the net change if both routes contribute to the same quantity.
- **Unknown** is appropriate when the routes are mutually exclusive and their
  relative frequency is missing.

This distinction determines which calculation to run. Kernel Lens represents
a field as named, typed nodes with directed relationships. A node might hold
a channel value, a workload's instruction count change, or the cost of an
entire suite. The author supplies the units, signs, and coefficients. The code
does not infer a graph from an arbitrary executable.

For measured Linux kernels, the [automatic extractor](linux_field/README.md)
constructs the workload graph from the boot image, matched compiler index
and actual profiler counts. The same solver handles both the measured graph
and a learned graph for predicting guest instructions.

| Question | Operation | Result |
|---|---|---|
| What path explains a large impact? | `field.propagate(seed)` | One witness per node |
| Does a smaller effect have stronger support? | `field.frontier(seed)` | All distinct magnitude and confidence tradeoffs |
| How do multiple changes combine? | `model.solve(seeds)` | Signed response at every node |
| What controls a particular output? | `model.adjoint(weights)` | Sensitivity to every input in one reverse solve |
| What changed between two sets of coefficients? | `old.compare(new, before, after, weights)` | Finite change, first-order estimate, and contributions |
| Which measurement would narrow a range most? | `model.observe(...).rank()` | Reduction in output radius per unit cost |

The two implementations share the same graph. Call `model = field.linear()`
only when the incoming contributions at each node can be added in compatible
units. A path score and a physical transfer coefficient have different meanings.

## Run the examples

From the repository root, use Python 3.11 or newer for the full test suite. The solver and Linux replay
use the standard library. The filter experiment also needs `cc` and a writable
checkout for two temporary executables. Its test skips when `cc` is unavailable.

```bash
python3 -B -m unittest discover -s hyperscale -p 'test_field*.py' -v
python3 -B -m hyperscale.field_binary
python3 -B -m hyperscale.field_replay --all-splits
```

The last command reads the archived Linux guest measurements. Add `--json` for
individual forecasts, error ranges, and aggregate scores. The replay runs
offline without booting a kernel.

To replay the later Linux study, use Python 3.11 or newer and run
`python3 -B -m hyperscale.linux_field.study verify`. This also reads the
four original kernel images, validates the historical profiles and checks
the new forecasts against 16 separate guest runs.

## 1. A path carries evidence

[ExecutionField](field_calculus.py) stores nodes by stable identifier. A node
has a layer and label. An edge has a relationship, nonnegative gain, sign
($+1$ or $-1$), and certainty in $[0,1]$. On a path $p$, the model multiplies
magnitudes and confidence scores separately.

$$
M(p)=M_0\prod_{e\in p}g_e,\qquad C(p)=C_0\prod_{e\in p}c_e
$$

These confidence scores are heuristics. Two edges can have the same underlying
evidence. Multiplication gives no guarantee of calibrated probabilities.

```python
from hyperscale.field_calculus import ExecutionField, Layer, Perturbation

field = ExecutionField()
field.add_node("input", Layer.DATA, "change in work")
field.add_node("total", Layer.OBSERVABLE, "net work")
field.connect("input", "total", "additional work", gain=8, certainty=0.5)
field.connect("input", "total", "avoided work", gain=3, certainty=0.9, sign=-1)

seed = Perturbation("input", "one extra unit", explanation="example")
paths = [p for p in field.frontier(seed) if p.node_id == "total"]
assert [(p.sign * p.magnitude, p.confidence) for p in paths] == [(8, 0.5), (-3, 0.9)]
assert field.linear().solve({"input": 1})["total"] == 5
```

### Why keep two paths?

A path dominates another at the same node when it has at least as much magnitude
and confidence, with a strict improvement in one of them. Neither path above
dominates the other. The earlier implementation kept whichever of these two
arrived last. Now `frontier` keeps both. `propagate` uses the largest magnitude,
then the highest confidence. Equal scores collapse to a single witness with
deterministic tie breaking by path length, node IDs, relations and sign.

Walks are processed a depth at a time. If a path of length three eventually
dominates one of length two, the shorter path has already propagated its
extra hop. This matters when the limit is three. With nonnegative score
multipliers, a dominated prefix cannot improve on the same continuation of
a dominating prefix with at least as many remaining hops.

The defaults are 12 hops and a magnitude cutoff of 0.001 **at every prefix**.
A tiny effect discarded early could have been amplified later. Set `cutoff=0`
to remove that pruning. The number of nondominated paths can grow exponentially.
Each retained `Impact` carries the node sequence, relations, sign, and seed
explanation. `summarize` sums magnitude times confidence by layer. Pass it
`propagate` results to count each reached node once.

## 2. A signed field adds contributions

Let $b$ be an input vector and $A_{vu}$ the coefficient from node $u$ to node
$v$. Sum the signed gains on parallel edges first. A missing input contributes
zero. Certainty never scales a numerical coefficient. Use a separately
specified uncertainty model when a number is uncertain.

$$
x=b+Ax,\qquad R=(I-A)^{-1},\qquad x=Rb
$$

The series expansion explains how the signal moves. The initial change is
$b$. One hop contributes $Ab$, two hops contribute $A^2b$, and so on.

$$
x=\sum_{k=0}^{\infty}A^k b
$$

In an acyclic graph the sum terminates. In a feedback loop with return gain
$1/4$, an input of 3 gives $3+3/4+3/16+\cdots=4$. A loop with return gain 1
would keep adding 3 indefinitely. A depth limit would yield a finite number
for either loop, so the steady-state API checks convergence separately.

### How the solve works

[LinearField](field_response.py) stores a snapshot. Later edits to the graph
require another call to `linear()`. Integer and `Fraction` inputs are exact.
A finite float is converted through its shortest decimal representation.
Use `Fraction(1, 3)` to specify one third exactly. The arithmetic guarantees
apply to the supplied numbers. Real measurements still have error.

The solver eliminates one variable $v$ at a time. Write $l=A_{vv}$ for its
current self-coupling. Substituting $x_v$ into each child equation replaces
the path from parent $u$ through $v$ to child $w$ with a direct contribution.

$$
A'_{wu}=A_{wu}+\frac{A_{wv} A_{vu}}{1-l}
$$

In parallel it eliminates the same nodes in a nonnegative matrix initialized
to $|A|$ entry by entry. Every return coefficient in this second calculation
must be strictly less than 1. Each elimination then sums a convergent
geometric series of absolute walk weights. Repeating the substitution proves
absolute summability for the aggregated matrix. Multiple individually weak
loops can jointly violate this condition.

Compilation raises `FeedbackError` if the check fails anywhere in the graph.
This is a sufficient test. Some signed systems would converge by cancellation
even though the absolute calculation fails. An example is the matrix with
both rows equal to $(1,-1)$. Its square is zero, but its absolute matrix
amplifies the vector $(1,1)$. Use bounded path analysis when only a finite
walk question is justified.

Sources and sinks cost no new links to eliminate. On other nodes the solver
prefers a small product of incoming and outgoing degrees. It stores the
resulting factors for both forward and transpose solves. Each subsequent
solve visits the stored coefficients a constant number of times. Dense
feedback can introduce many new coefficients, and exact numerators and
denominators can grow. The 10,000-input test exercises a sparse average
with one output. It provides no timing guarantee for a dense graph.

## 3. When the program changes its own transfer rules

Suppose the new version changes both the input and how two nodes interact.
Use the same node IDs and units on both sides. Write subscripts 0 and 1
for original and revised quantities. Subtract the two field equations and
collect terms with the **new** matrix on the left.

$$
(I-A_1)(x_1-x_0)=(b_1-b_0)+(A_1-A_0)x_0
$$

The right side is the local perturbation $d$. There are two useful ways to
propagate it.

$$
\Delta x=R_1d,\qquad \Delta x_{\mathrm{first}}=R_0d
$$

The first expression is exact for the two linear models. The second is the
first-order approximation along a straight interpolation of the inputs and
coefficients. Their difference is $R_1(A_1-A_0)R_0d$. Paths that traverse
changed links repeatedly can make this remainder large.

```python
from fractions import Fraction
from hyperscale.field_response import LinearField

old = LinearField(["x", "y"], [("x", "y", 2)])
new = LinearField(["x", "y"], [("x", "y", 3), ("y", "x", Fraction(1, 6))])
change = old.compare(new, {"x": 2}, {"x": 3}, {"y": 1})

assert change.delta == {"x": 4, "y": 14}
assert change.first_order_output == Fraction(16, 3)
assert change.output_delta == 14
assert change.by_source == {"x": 6}
assert change.by_link == {("x", "y"): 4, ("y", "x"): 4}
```

Originally $x=2$ and $y=4$. The new equations are $x=3+y/6$ and $y=3x$.
Solving them gives $x=6$ and $y=18$. The measured quantity in this example
is $y$, so its change is 14. Ignoring the revised feedback in the transport
step would predict only $16/3$.

The decomposition uses the original state to compute local perturbations
and the revised graph to transport them. Its three contributions sum to
$6+4+4=14$. Reversing the convention can distribute interactions differently.
Parallel relations between the same ordered pair are attributed together.
The result describes one exact accounting convention within the model.

## 4. Running the calculation backwards

For a scalar quantity $J=w^T x$, solve the transposed system once.

$$
(I-A^T)\lambda=w,\qquad J=\lambda^T b
$$

Each $\lambda_u$ tells us the change in $J$ for a one-unit change in $b_u$.
This is useful when the suite has thousands of inputs but the decision
depends on one total. The reverse solve reuses the elimination factors,
interchanging parent and child roles. One can verify the result independently
by checking $w^T x=\lambda^T b$.

For the finite change in section 3, use the revised adjoint $\lambda_1$.
The source contribution at $v$ is $\lambda_{1,v}\Delta b_v$. The link
contribution from $u$ to $v$ is $\lambda_{1,v}\Delta A_{vu}x_{0,u}$.
Summing them gives the output change returned by `compare`.

### Uncertainty that moves several inputs together

Represent uncertain inputs by named directions $d_k$. Each direction has
one unknown coefficient $z_k$ ranging over $[-1,1]$. Several nodes can
move together within one direction. The allowed set permits every combination
of the different coefficients.

$$
b=\bar b+\sum_k d_k z_k,\qquad J=\lambda^T\bar b+\sum_k(\lambda^T d_k) z_k
$$

For fixed transfers the exact output radius over this box is

$$
r=\sum_k |\lambda^T d_k|
$$

The triangle inequality gives the upper bound. Choosing each coefficient
to match the sign of its projected direction reaches that bound. The
**sum inside each direction** matters. A shared uncertainty can cancel
before taking the absolute value.

```python
from hyperscale.field_response import LinearField

model = LinearField(["a", "b", "total"], [("a", "total", 2), ("b", "total", -1)])
answer = model.observe(
    {"a": 3, "b": 1}, {"total": 1},
    factors={"common": {"a": 1, "b": 2}, "left": {"a": 2}, "right": {"b": 1}},
)
assert answer.value == 5
assert answer.effects == {"common": 0, "left": 4, "right": -1}
assert answer.interval == (0, 10)
assert answer.rank() == [("left", 4), ("right", 1)]
assert answer.rank({"common": 1, "left": 8, "right": 1})[0] == ("right", 1)
```

Learning one factor exactly removes $|\lambda^T d_k|$ from the radius.
`rank` divides that reduction by the supplied positive cost, with unit cost
by default. Zero-effect factors drop out. Here the common direction changes
both inputs and leaves the output fixed. The ranking assumes one perfect
measurement of a factor. It does not optimize a multi-query budget, model
noisy observations, or estimate the probability that an interval holds.

## 5. Checking the math against two compiled programs

[The C filter](field_filter.c) couples two channels. For each integer input
pair $(u,v)$ from $-50$ through $49$ on each axis it starts both channels
at zero and performs 96 synchronous updates. The second channel always uses
the **previous** first channel. The two builds differ in their coefficients.

| Build | Left update | Right update |
|---|---|---|
| Original | $u+R/4$ | $v+L/2$ |
| Revised | $u+R/2$ | $v-L/4$ |

Both report the raw difference $L-R$ and a second value limited to the range
$[-32,32]$. Each update contracts the maximum channel error by at least a
factor of two. After 96 rounds, rounding in the C calculation dominates the
remaining theoretical iteration error at these inputs.

[The verifier](field_binary.py) computes the two unit-input responses before
compiling either binary. Every raw prediction is a linear combination of
those responses. It then builds the C source twice with `cc -std=c11 -O2`,
runs each executable, checks distinct hashes and identical input coverage,
and compares both outputs and their finite differences. The C program uses
iteration and the Python model uses rational elimination.

| Check across 10,000 paired inputs | Observed here |
|---|---:|
| Maximum absolute error across original, revised, and change in raw output | $1.87 \times 10^{-14}$ |
| Maximum absolute error with the output limit included | $1.42 \times 10^{-14}$ |
| Mean absolute error of the first-order raw change | 7.04652 |
| Changes missed when the output limit was omitted | 4,913 |

The absolute tolerance is $10^{-12}$. Exact arithmetic describes the model.
The C comparison is numerical. The verifier applies the specified limit
**separately to each predicted endpoint** and then subtracts. Applying it to
the change alone would be a different function. The failed control shows how
a correct linear calculation can give the wrong program answer when an
output rule is missing. A nonlinear operation inside the feedback loop would
require a different solver.

## 6. A Linux experiment with recorded measurements

[The replay](field_replay.py) asks how closely two separately measured
changes predict their combined kernel instruction cost. It uses the existing
[four-build comparison](../kernel-system/REPORT.md#how-much-did-the-source-changes-add)
with seven matched groups, one guest per build per group and 35 workloads
per guest. These are the archived x86-64 measurements for Linux 6.12.123.

| Symbol | Build | What was measured |
|---|---|---|
| $B$ | `base` | Original |
| $S$ | `stack` | Reporting edits |
| $C$ | `locality` | Profile-guided compiler changes |
| $T$ | `tuned` | Combined build, withholding pre-edit profiles for edited files |

The replay joins [trial identities](../kernel-system/results/tuned/components.json)
and [image hashes](../kernel-system/results/builds.csv) to the
[recorded counts](../kernel-system/results/instruction-counts.csv).
It checks matching recorded outputs, excludes the `noop` control, and
requires a full set of measurements for each group. It recomputes 245
workload interactions and seven suite interactions against the
[published values](../kernel-system/results/interaction.csv) to nine decimal
places. This checks the archived tables against one another. The replay
does not rebuild the images or collect new guest measurements.

### The field for a single group

For each workload $j$, add the two standalone percentage changes. Measure
the discrepancy from the combined build in percentage points of the original
kernel count.

$$
a_j=100\frac{S_j+C_j-2B_j}{B_j},\qquad
i_j=100\frac{T_j-S_j-C_j+B_j}{B_j}
$$

The interaction includes build choices, differences in workload behavior,
and measurement variation. Its median at suite level across the seven groups
is $+0.360473$ percentage points. Here the combined build saved fewer
instructions than simple addition suggested.

Estimate a correction $m_j$ using the median of each workload's interactions
in groups 1–4. Set $r_j$ to the largest absolute deviation from that median
in those four groups. On a later group, the data available to `forecast`
are $B,S,C$ and the earlier estimates. Its 106 nodes consist of 70 component
inputs, 35 workload totals and one suite total.

$$
w_j=\frac{B_j}{\sum_k B_k},\qquad
\hat y=\sum_j w_j(a_j+m_j)
$$

These weights recover the percentage change of **summed counts**. Averaging
percentages equally would overrepresent small jobs. The adjoint gives
$\partial\hat y/\partial m_j=w_j$. At equal measurement costs the rule picks
the largest $w_j r_j$. It then reveals one combined workload and adds
$w_j(i_j-m_j)$ to the estimate. The other combined counts are used for
evaluation and comparison policies only.

### What happened when one workload was revealed?

The selected workload was `copy` in all three groups. Negative numbers
indicate fewer guest kernel instructions. The final column counts individual
workload interactions outside their fitted ranges.

| Group | Actual | Simple sum | Corrected | After measuring `copy` | Outside range |
|---|---:|---:|---:|---:|---:|
| 5 | −7.259% | −7.774% | −7.444% | −7.414% | 7/35 |
| 6 | −7.257% | −7.448% | −7.119% | −7.211% | 9/35 |
| 7 | −7.368% | −7.729% | −7.400% | −7.399% | 5/35 |

The aggregate landed inside the model interval in each group, while 21 of
105 individual measurements missed their ranges. An exact bound over the
assumed box can fail as a prediction if the true input is outside that box.

### Does the measurement policy beat simpler choices?

The table reports **mean absolute suite error in percentage points**. The
last column repeats the same rules over all 35 ways of choosing four groups
for calibration and three for scoring. These splits share observations.

| Forecast | Groups 5–7 | All splits |
|---|---:|---:|
| Zero change | 7.294839 | 7.312549 |
| Median combined change in earlier groups | **0.057669** | 0.114704 |
| Simple sum of standalone changes | 0.355456 | 0.307557 |
| Sum plus one suite interaction median | 0.132909 | 0.171587 |
| Per-workload interaction medians | 0.118166 | 0.162835 |
| Per-workload medians plus one uniformly chosen job | 0.115112 | 0.158913 |
| Per-workload medians plus the largest baseline job | 0.086193 | **0.110889** |
| Per-workload medians plus the highest ranked measurement | 0.077009 | 0.132518 |

The uniform comparison averages absolute errors over every possible single
job. The historical median needs no current component measurements. It has
access to earlier measurements of the same combined build, a significant
advantage when forecasting a repeat. The ranked measurement beat history
in 14 of 35 splits. Reducing a worst-case radius and minimizing average
prediction error are different objectives.

This experiment is retrospective. The graphs here express how workload
counts combine, with a fitted interaction term. They say little about a
new subsystem, unseen edit, physical CPU speed, or elapsed time. A useful
prospective test would freeze the graph, measurement costs, decision rule,
and baselines before collecting any combined results for a new build.

## Verification map

- [Calculus tests](test_field_calculus.py) check edge order, depth limits,
  exhaustive walks on 25 small graphs, cancellation, feedback rejection,
  box corners, 10,000 simultaneous inputs, and both compiled programs.
  Forty deterministic random signed systems check the forward equations,
  transpose equations, duality, and exact finite changes against direct solves.
- [Replay tests](test_field_replay.py) check unequal workload weights, a
  one-instruction discrepancy, the historical scores and all 35 splits.
  Doubling every unselected combined result changes the scoring data while
  leaving the selected forecast unchanged.
