# Kernel Lens

Kernel Lens measures how Linux changes affect real workloads in isolated
QEMU guests and traces known binaries to matching source files. The
binary-first experiments write Linux programs directly as executable bytes.
Both projects ask how much we can learn from one working binary before
we build or run the next one.

**[Continue from the latest checkpoint](HANDOFF.md)** · **[Full systems guide](kernel-system/README.md)** · **[Measurement methods](kernel-system/METHODS.md)** · **[Results](kernel-system/REPORT.md)**

## Start here

**[Free-form requests to Linux executables](binary-first/natural/README.md)**
· [Model inventory](model-archive)
· [Restore the 4B and 9B weights](binary-first/natural/backup)

**[Generate a Linux application from a structured prompt](binary-first/apps/README.md)**
· [Offline studio](binary-first/apps/Studio.html)
· [Results](binary-first/apps/RESULTS.md)
· [Small checkout and replay](binary-first/apps/REPRODUCE.md)

The structured-prompt experiment learns byte encodings for search, sorting, HTTP
reports, PNG encoding, table queries and a Linux socket filter. The
native writers turn structured prompts into files without calling a
compiler. The reader recovers equivalent C for those families. All 4,608
[current table programs](binary-first/apps/table/README.md) matched
their reference outputs. Their summed execution time was close to GCC
on 31 jobs, with a 1.026× paired ratio in favor of the direct writer.

The [confined batch writer](binary-first/apps/bulk/README.md) created
and exported 256 programs with digest checks in 5.26 ms on one host,
down from 73.78 ms with one invocation per program. The same task used
92.33% fewer guest kernel instructions. A local socket filter saved
16.15% elapsed time on an error-log replay and added 15.21% when every
message was valid. The 180 boots across six stock Linux releases
include [six that generated and ran the applications inside the guest](binary-first/apps/boot/README.md).

For an overview of the earlier work, download the [interactive progress report](docs/Progress.html)
and open the saved file in a browser. Compare single and batch generation
times and see what changes when applications also collect system metrics.

**[Six Linux releases, 147 images and 902 comparisons](hyperscale/WORKLOAD_RESULTS.md)**.
These kernel experiments tested whether a reference profile and
earlier measurements could predict the cost of a changed image. On
Linux 6.14.11 measuring one build reduced average forecast error by
17.2% on twelve others. On Linux 6.13.12 the model missed all 28
individual job increases above 0.5%. The model remains a research tool.
Use the [offline explorer](hyperscale/decisions/README.md) to inspect
any cycle or [replay the results](hyperscale/unseen/REPRODUCE.md).

**[Binary-first research](binary-first/INNOVATIONS.md)** explores a separate
question. Can a model write a working program before any source exists?
Use a [small checkout](binary-first/CHECKOUT.md) to skip the archived
kernel builds.
Try the [prompt-to-executable demo](binary-first/words/README.md),
the [batch writer for up to 256 programs](binary-first/batch/README.md),
the [standalone checker for the whole archive](binary-first/check/README.md),
the [standalone neural writer](binary-first/lab/README.md), the
[offline filter studio](binary-first/studio/README.md) or the
[CustomTkinter prompt demo](binary-first/README.md). The neural executable
itself is directly encoded x86-64. It produced 6,129 verified programs
from 15,210 held-out grayscale functions. The exact writer covers all
15,210. A [second learned transformation](binary-first/lanes/README.md)
emits a 16-pixel loop from a recognized scalar program. On the largest
grayscale input, the median paired speedup for creation, validation
and one use was 2.65× starting from a short text prompt. In a separate
[batch experiment](binary-first/check/README.md), creating and statically
checking 256 filters in memory took a median 3.22 ms. Saving and executing
them as well took 157.38 ms. The kernel measurements still use
conventional Linux builds.

### Earlier studies and tools

1. Open [Workload-Results.html](kernel-system/Workload-Results.html) locally in a desktop browser. Select a workload and compare its paired instruction counts. The page works offline.
2. To try the smaller end-to-end example, open [Kernel-Lens.html](kernel-lab/Kernel-Lens.html) and choose [the targeted kernel](kernel-lab/bin/targeted/bzImage) in **Identify binary**. No installation, boot or module loading is required.
3. For the wider experiment, read the [kernel guide](kernel-system/README.md). The [handoff](HANDOFF.md) records which builds have been measured, which reports have been regenerated and which work remains.
4. Try the [executable field calculus](hyperscale/FIELD_CALCULUS.md). It propagates simultaneous changes, measures how much each input affects an output, and checks its predictions against two compiled filters and recorded Linux workloads.
5. [Extract a Linux execution field](hyperscale/linux_field/README.md) or forecast a candidate run from one new reference measurement. The study links 14 verified boot images to 35 workloads each and checks its predictions on fresh QEMU guests.
6. [Forecast an unmeasured Linux build](hyperscale/unseen/README.md). The new study publishes predictions before the first candidate boot and checks them across releases and workload suites.

The tool matches recorded hashes, uses compiler location records and ranks possible source locations when a prior label is missing. It can abstain. It cannot recover the original source of an arbitrary binary. Only verified locations become navigation links.

## Predicting a repeat run

The [Linux field study](hyperscale/linux_field/README.md) froze 280 workload predictions before starting eight candidate boots. The field beat the historical median on five of eight pairs, reducing mean absolute error by **17.44%** from 0.105648 to 0.087222 percentage points. A simpler forecast using the new reference total and the historical mean candidate count reached 0.088175. Most of the gain came from having the new reference measurement.

The measured `tuned` kernel used a median **7.307677% fewer guest kernel instructions** than `base` across these eight pairs. Both were existing x86-64 builds. See [the per-pair chart](hyperscale/linux_field/results/forecasts.svg) and [the raw counts and verification commands](hyperscale/linux_field/README.md#reproduce-the-results). The new comparison measures instruction counts under QEMU and forecasting accuracy for these builds.

## What the wider experiment measured

The wider x86-64 comparison pairs `broadopt` with `broadbase`. It combines three reporting changes with profile-guided compiler decisions. The figures below are median changes over seven matched groups per suite. Negative values mean fewer guest instructions.

| Suite | Workloads | Kernel | Including userspace |
|---|---:|---:|---:|
| Main workloads | 35 | −7.472% | −1.749% |
| Applications | 7 | −6.155% | −0.tree fiddy (this is a joke)% |
| Node Exporter | 3 | −11.325% | −0.822% |
| PostgreSQL | 4 | −5.679% | −0.761% |

[Per-workload results](kernel-system/results/wide-workloads.csv) and [all paired counts](kernel-system/results/wide-workload-pairs.csv) preserve individual outcomes. Guest instruction counts do not establish wall-clock speedups on hardware. The project inventories the Linux release. Only selected architectures, configurations and executed paths have measurements. Treat all patches as research candidates requiring review.

## Project map

| Directory | What to open |
|---|---|
| [binary-first](binary-first/INNOVATIONS.md) | Direct machine-code experiments, a working prompt demo, a trained neural ELF and the exact comparison writer |
| [kernel-system](kernel-system/README.md) | Workload harnesses, versioned models, source patches, tests and evidence |
| [hyperscale/linux_field](hyperscale/linux_field/README.md) | Linux image extraction, measured fields, repeat-run forecasts and independent checks |
| [kernel-lab](kernel-lab/README.md) | Original nine-build sorting study, [methods](kernel-lab/METHODS.md) and [change log](kernel-lab/CHANGES.md) |
| [docs](docs/README.md) | Research notes, PDFs, interactive explanations and the sequence of synthetic experiments |
| [exports](exports) | Row-level example outputs and generated Python examples |

## Earlier studies

The following labs use synthetic decisions and invoice examples. Their sample sizes and success rates describe those exercises. They do not measure Linux defects.

1. [Prioritize waiting decisions](reverse-triage/README.md)
2. [Learn which cases can share evidence](evidence-map/README.md)
3. [Trace a missing invoice digit](invoice-demo/README.md)
4. [Select a test under a budget](next-invoice-tests/README.md)
5. [Generate an invoice regression test](field-invoice-generator/README.md)
6. [Learn an expected result](invoice-oracle-lab/README.md)
7. [Learn intent from earlier repairs](invoice-intent-lab/README.md)
8. [Investigate an overconfident prediction](invoice-confidence-lab/README.md)
9. [Limit the effect of a mistaken answer](invoice-answer-lab/README.md)

## Source and licensing

The original Linux licensing files are in [kernel-system](kernel-system/COPYING) and [kernel-lab](kernel-lab/COPYING). Preserve path-specific licensing, SPDX headers and notices. The experiment uses disposable guests and makes no changes to a host bootloader. The repository excludes credentials, unrelated workspace content, dependency caches and transient build directories.

## Scientific paper: Binary execution fields and inference-surface-guided kernel repair

### Abstract

This project studies binary-to-source reasoning for Linux-kernel security repair. A binary is represented as a **binary execution field**: attributed control-flow, data-flow, memory, synchronization, privilege, output, and provenance structures. A proposed repair is evaluated through an **inference surface** that predicts how this field changes across inputs and environments, while reserving direct execution for the most informative experiments. The workflow combines source contracts, binary identity, mutation testing, generated boundary tests, sanitizer checks, KUnit tests, isolated boots, and cautious performance measurement.

The experiments produced a reproducible checkpoint containing fourteen documented upstream kernel repair cases, a 3,072-candidate mutation campaign, 12,582,912 fixture evaluations, generated tests that exposed 27 false-positive repair survivors, and a complete baseline/optimized kernel build pair. The central result is methodological: ML is useful for ranking evidence and selecting experiments, but it is not reliable enough to authorize a kernel repair without independently verified invariants.

### 1. Mathematical model

For binary $B$, input/workload $x$, and environment $e$, define a trace

$$
\tau(B,x,e)=(c,m,s,p,o),
$$

where $c$ is control flow, $m$ memory events, $s$ synchronization, $p$ privilege and externally visible effects, and $o$ outputs. The execution field is

$$
\Phi(B)=\{G_c,G_d,G_m,G_s,G_p,H\},
$$

with attributed graphs and provenance hash set $H$. A repair $r$ maps $B_0$ to $B_r$. Acceptance is fail-closed:

$$
\mathrm{accept}(r)=1 \iff V_{sec}(B_r)\land V_{inv}(B_r)\land V_{prov}(B_r).
$$

The three predicates respectively establish removal of the targeted fault, preservation of legitimate behavior, and correspondence between reviewed source, configuration, and tested binary.

An inference surface models field differences:

$$
\Delta\Phi=F_\theta(\Phi(B_0),\Phi(B_r),x,e),
$$

with uncertainty $u_\theta$. Running it backwards selects the next query by expected information gain per cost:

$$
q^*=\arg\max_q \frac{\mathbb{E}[H(Y\mid D)-H(Y\mid D,q)]}{C(q)},
$$

where $Y$ is the repair decision, $D$ existing evidence, $H$ entropy, and $C(q)$ compilation, boot, sanitizer, and review cost. The model recommends tests; it never manufactures evidence.

### 2. Learning repair intent

Each validated repair is stored as

$$
z_i=(\Phi(B_i),r_i,\mathcal T_i,\mathcal O_i,y_i),
$$

where $\mathcal T_i$ is its tests, $\mathcal O_i$ its invariants, and $y_i$ its validated outcome. A family embedding $h_i=f_\theta(\Phi(B_i),\text{source context},\text{fault signature})$ supports evidence retrieval. Similarity shares candidate evidence only; it does not prove shared intent. Reuse therefore requires a registered family, matching source contracts, and an observed fault.

### 3. Experimental pipeline

The pipeline pins source, compiler, configuration, patch, and tool versions; extracts source and binary features; defines security predicates and legitimate controls; generates and compiles candidate transformations; evaluates fixture states; generates boundary tests; rebuilds real kernel objects; runs KUnit, contracts, sanitizers and boots; then measures performance with paired AB/BA layouts and stability gates. Evidence is added to the model only after replay and independent review.

The mutation campaign evaluated 3,072 source-expression candidates across six known fixture families. It performed 12,582,912 fixture evaluations in 252.12 seconds, rejected 2,840 candidates, proved 205 bounded-equivalent candidates, and left 27 TIPC survivors that were initially unproven. A refinement pass generated 115 new boundary states and four legitimate controls; these tests exposed all 27 apparent survivors. One carefully selected boundary state covered the entire survivor set.

### 4. Binary-to-source case study

The NFC LLCP parser study identified a length-sensitive read in a direct/AGF path. The candidate repair made the socket buffer mutable and required the header plus reason field to be pullable before access. Strict short-payload and nonlinear-buffer fixtures failed before the repair and passed afterward, while 37 legitimate and rejection controls remained valid. The corresponding kernel object was rebuilt and its executable text changed. This remains a scoped research finding, not a claimed newly discovered CVE: full-stack reachability and full-kernel runtime validation are separate requirements.

### 5. Optimization and negative results

The optimization search explored 4,096 literal specializations over two fast paths. All 16,781,312 subject/state checks passed the functional harness, but the apparent training winner failed reserved validation. Native timing controls varied materially, so placement and sampling could not be separated from a genuine speedup. The optimized kernel was built and tested, but no blanket performance improvement was claimed. An inference surface must be able to reject its own attractive hypothesis.

### 6. Kernel verification and learned behavior

Baseline and optimized kernels passed fresh 176-case KUnit suites with one expected skip, plus source-contract, module-hash, ELF-bound, build-ID, and source-hash checks. The model performed well within known families, but family/operator transfer was approximately chance (about 50% balanced accuracy). Thus ML learned local regularities, not universal vulnerability intent. Abstention, family calibration, source contracts, and fail-closed routing are mandatory.

### 7. Limitations and reproducibility

These experiments do not discover thousands of real zero-days, prove absence of vulnerabilities, or establish universal kernel speedups. Generated mutations are controlled hypotheses, not independent vulnerabilities. Sanitizer success is not semantic proof, KUnit success is not workload proof, and instruction counts are not wall-clock measurements. Every consequential claim must terminate in an independently replayable test, a source-to-binary proof, and an explicit uncertainty statement.

The future objective is

$$
\max \; \mathbb E[\text{risk reduction}]-\lambda_1\text{execution cost}-\lambda_2\text{review cost}-\lambda_3\text{false confidence},
$$

subject to the fail-closed safety constraints above. Binary execution fields can make repair evidence more searchable and experiments more selective, but they do not replace engineering judgment or independent verification.

## A clearer theory of binary execution fields

### The motivating change in viewpoint

A conventional binary view is a file-centric view: bytes are decoded into instructions, instructions are grouped into basic blocks, and blocks are connected into a control-flow graph. That representation is indispensable, but it answers only a narrow question: *what could execute according to the static artifact?* Kernel security work asks a different question: *what behavior can the machine exhibit when this artifact interacts with memory allocators, interrupts, concurrency, user input, hardware, and other kernel subsystems?*

Binary execution field theory is a proposal for representing that larger object. It does not claim that a binary has a single deterministic meaning independent of context. Instead, it models a family of context-indexed behaviors. For an executable object $B$, input $x$, environment $e$, scheduler trace $s$, and machine state $m$, define the observable behavior

$$
\mathcal{B}(B,x,e,s,m) = (\text{control},\text{memory},\text{effects},\text{outputs},\text{faults}).
$$

The **field** is the structured collection of these behaviors, their dependencies, and their provenance. A field is therefore closer to a physical field than to a list: a local change can propagate along dependency edges, and the effect of that change depends on the point at which the field is sampled.

### What is inside a field?

The proposed representation organizes evidence into these layers.

| Layer | Question | Typical evidence |
|---|---|---|
| Control | Which paths can execute? | CFGs, call graphs, branch predicates, reachability traces |
| Data | Which values depend on which inputs? | SSA-like dependencies, taint, range facts |
| Memory | Which objects are read, written, freed, or aliased? | allocator events, object bounds, lifetime edges |
| Synchronization | Which orderings are required? | locks, atomics, interrupts, scheduler interleavings |
| Privilege | Which authority crosses the boundary? | credentials, namespaces, ioctl/syscall transitions |
| Protocol | Which state machine is being implemented? | packet fields, parser states, rejection states |
| Observable effect | What can a user or device observe? | return codes, files, sockets, timing, counters |
| Provenance | What exact artifact produced the observation? | source hashes, object hashes, build IDs, configs |

These layers are linked. A length field in a packet may influence a branch, a pointer arithmetic expression, an allocation size, a read, and a later user-visible response. A binary field stores those links so a repair can be inspected as a change to a causal neighborhood rather than as an unexplained instruction delta.

### A formal field representation

Let $V$ be the set of instructions and basic blocks, and let $E$ be typed dependency edges. We represent a field as a labelled graph

$$
\Phi(B,e)=\big(V,E,X,W,H\big),
$$

where $X$ contains input and state variables, $W$ contains observed weights such as frequencies or costs, and $H$ contains provenance hashes. Each node has a feature vector

$$
z_v = [\text{opcode},\text{source},\text{types},\text{ranges},\text{privilege},\text{lifetime}].
$$

Each edge has a relation label such as `control`, `data`, `memory`, `lock`, `protocol`, or `source-maps-to`. A trace samples a path through this graph. A campaign samples many paths and accumulates a distribution rather than a single trace.

For a proposed repair $r$, the field delta is

$$
\Delta_r = \Phi(B_r,e)-\Phi(B_0,e).
$$

The delta is useful only when accompanied by a coverage set $\mathcal{C}$. A claim about behavior outside $\mathcal{C}$ is an extrapolation, not an observation.

### Computing a perturbation

Subtraction above is shorthand. First match quantities with the same meaning and units across builds. An instruction address alone can move when the compiler changes layout. In the [executable calculus](hyperscale/FIELD_CALCULUS.md), the model author supplies aligned nodes and signed coefficients. The Linux replay aligns workload identities and checks image and trial records.

For an additive quantity, let $x=b+Ax$ describe how inputs $b$ and transfers $A$ determine the result. If the change affects both, its local effect is $\Delta b+\Delta A x_0$. The revised graph carries that effect to the outputs.

$$
\Delta x=(I-A_1)^{-1}(\Delta b+\Delta A x_0)
$$

We can also start from a specific output $w^T x$ and ask how strongly each input affects it. One reverse solve gives the sensitivity vector $\lambda$.

$$
(I-A^T)\lambda=w
$$

The [compiled filter example](hyperscale/field_binary.py) tests this calculation on 10,000 input pairs. The [Linux replay](hyperscale/field_replay.py) uses the reverse solve to choose one workload to measure. It also shows a limitation. Across 35 overlapping splits of seven archived groups, the selected measurement beat the historical median in 14 splits. A large sensitivity alone does not establish which measurement will best predict a repeat run.

The [follow-up experiment](hyperscale/linux_field/README.md) uses matched profiles to learn how deviations in a new reference run propagate to estimated candidate counts. On the original `base` versus `tuned` archive this reduced mean absolute error from 0.114704 percentage points for the historical median to 0.037246, beating the median on all 35 splits. Using the historical mean candidate count and the new reference total alone scored 0.039555. That comparison separates the value of a new reference measurement from the extra gain due to the learned coefficients. The guide reports the broader archive replay and the separately frozen predictions for eight new pairs.

### Why inference surfaces are needed

Suppose there are $N$ candidate vulnerabilities, $M$ possible tests, and $K$ plausible environments. Exhaustive execution has rough cost

$$
T_{\mathrm{exhaustive}} = O(NMK).
$$

For a kernel, $K$ is effectively unbounded because it includes packet shapes, allocator histories, CPU counts, timing, device responses, and concurrent schedules. The inference surface reduces the first pass to a selective problem. It estimates which tests distinguish candidate explanations, then sends only high-value tests to execution.

The selection policy can be written as

$$
q^* = \arg\max_{q \in \mathcal{Q}} \frac{\mathbb{E}[\Delta \text{risk}(q)]}{\text{compile}(q)+\text{run}(q)+\text{review}(q)}.
$$

The numerator is not “how many tests pass.” It is how much the test separates a safe repair from a plausible regression. This is why a single boundary state can be more valuable than thousands of ordinary inputs.

### The reverse direction

Forward inference asks: “Given this test, what might happen?” Reverse inference asks: “Given the uncertainty we still have, which test or engineer question should happen next?” The reverse surface consumes:

* unresolved field differences;
* competing oracle hypotheses;
* transfer uncertainty between repair families;
* historical regression patterns;
* execution cost and availability;
* the blast radius if a wrong answer is generalized.

For each possible query $q$, the system estimates a posterior over outcomes. It chooses a query when the expected posterior contraction is larger than its cost. If the posterior remains broad after cheap tests, the system escalates to a more expensive sanitizer run, a kernel boot, or an engineer question. The process is therefore a controlled sequence of experiments rather than a single model prediction.

### Learning invariants without confusing bugs with intent

The hardest problem is oracle generation. A behavior that changes after a patch may be the intended fix, an unintended regression, or an unobserved consequence. The system classifies candidate invariants by origin:

1. **Specification invariants** come from documented interfaces, source comments, protocol standards, or explicit reviewer decisions.
2. **Mechanically derived invariants** come from object bounds, type constraints, lock rules, and source-to-binary correspondence.
3. **Empirical invariants** are repeated observations across validated repairs and workloads.
4. **Hypothesized invariants** are model suggestions that still require human confirmation.

Only the first three classes can gate a repair automatically. A hypothesized invariant can generate a test, but it cannot authorize a release. This distinction is the practical answer to the question “How does the model know what should remain invariant?” It does not know by intuition; it learns candidates from evidence, labels their provenance, and waits for validation.

### Guarding against confident errors

Confidence is tracked as a vector rather than a scalar:

$$
\mathbf{c} = (c_{\mathrm{calibration}},c_{\mathrm{coverage}},c_{\mathrm{transfer}},c_{\mathrm{provenance}}).
$$

The release gate uses the weakest component:

$$
c_{\mathrm{gate}} = \min(\mathbf{c}).
$$

This prevents a highly calibrated model on familiar fixtures from hiding zero transfer confidence on a novel subsystem. The system also maintains a disagreement score across models, source rules, and replay results. High confidence plus high disagreement is treated as an escalation signal, not a green light.

### Engineering innovations from the experiments

The experiments produced several reusable ideas:

* **Meta-dispatch mutation:** compile one sanitizer-enabled dispatcher and vary literals at runtime, while retaining exact candidate identities and replay records.
* **Boundary-first refinement:** generate tests around the smallest unresolved range, length, lifetime, or state transition rather than sampling uniformly.
* **Evidence routing:** reuse evidence only when family identity, contracts, and fault signatures agree; otherwise abstain.
* **Source-to-binary gates:** pause execution until source hashes, object hashes, build IDs, configuration, and ELF bounds match the reviewed record.
* **Performance skepticism:** require stable controls, reserved workloads, and paired layouts before calling an instruction-count change a speedup.
* **Negative-result preservation:** store rejected optimizations and failed transfers as first-class training evidence so the system learns where not to generalize.

### Interpreting the Linux results

The project should be read as a rigorous research instrument, not as an autonomous vulnerability factory. Fourteen documented upstream repair cases provided a grounded baseline. The mutation study demonstrated high throughput but also showed that many textual candidates collapse into the same behavioral outcome. The generated boundary tests were more important than the raw candidate count because they found the cases that looked safe under the initial fixture set. The optimization study demonstrated that functional equivalence and a promising model score are insufficient to establish a real performance improvement.

The result is a disciplined division of labor. Machines explore, cluster, rank, replay, and measure. Engineers define intent, review contracts, interpret novel behavior, and decide whether evidence is sufficient for a release. The inference surface makes that collaboration faster by identifying the next most informative action, not by replacing the person responsible for the kernel.

### Reproducibility checklist

For every reported repair or optimization, the repository should contain:

1. the exact source revision and configuration;
2. the patch or transformation in reviewable form;
3. source and binary hashes;
4. the generated fixture and oracle definitions;
5. sanitizer, KUnit, and source-contract results;
6. negative controls and rejected candidates;
7. performance controls, workloads, and raw measurements;
8. model version, feature schema, and calibration data;
9. independent replay records;
10. a clear statement of what was *not* proven.

This final item is part of the science. A binary execution field can make uncertainty explicit and actionable, but it cannot make finite experiments infinite. The trustworthy output of the system is therefore a bounded claim with a reproducible path to the evidence that supports it.

### Extended research note: from traces to a scientific operating system for repair

#### Why “binary behavior” needs a field model

Traditional binary analysis asks what instructions exist. Security repair asks a harder question: what changes in the machine's behavior if one instruction, predicate, length check, or memory transition is changed? The answer depends on path reachability, allocator state, packet shape, concurrency, privilege, compiler lowering, and the environment in which the binary executes. A flat disassembly cannot preserve all of those dependencies.

We therefore treat a binary as a field over several coupled spaces. Let $v$ be an instruction or basic block, $e$ an environment, and $x$ an input. A field value can be written as

$$
\mathcal{F}(v,x,e)=\big(\rho_v,\mu_v,\chi_v,\pi_v,\omega_v\big),
$$

where $\rho_v$ describes reachability, $\mu_v$ memory behavior, $\chi_v$ control and data dependencies, $\pi_v$ system effects, and $\omega_v$ externally observable output. Each observation belongs to a specific build and execution context.

This representation makes a repair a field perturbation rather than a textual diff:

$$
\delta_r(x,e)=\mathcal{F}(B_r,x,e)-\mathcal{F}(B_0,x,e).
$$

The desired perturbation is sparse: it should remove the vulnerable behavior while preserving unrelated behavior. A useful objective is therefore

$$
J(r)=L_{\mathrm{fault}}(r)+\lambda L_{\mathrm{drift}}(r)+\gamma L_{\mathrm{uncertainty}}(r).
$$

The third term is essential. A system that is uncertain but explicit is safer than one that silently converts missing coverage into confidence.

#### The inference surface as a controlled approximation

Directly executing every kernel candidate over every possible input is impossible. The inference surface approximates the relationship between source transformation, binary field, and test outcome:

$$
P(Y\mid B_0,B_r,x,e,D)=F_\theta\big(\Phi(B_0),\Phi(B_r),x,e,D\big),
$$

where $D$ is the accumulated evidence set and $Y$ includes security, compatibility, and performance outcomes. The system never treats $P(Y\mid\cdot)$ as proof. It uses it to decide which measurement is most valuable next.

For a candidate query $q$, we can express the value of information as

$$
\mathrm{VOI}(q)=\mathbb{E}_{a\sim P(a\mid q,D)}
\left[\min_r R(r\mid D)-\min_r R(r\mid D,a)\right]-C(q),
$$

where $a$ is the observed answer, $R$ is residual decision risk, and $C(q)$ is execution plus review cost. A backward-running inference surface chooses the query with maximum positive VOI. If no query has positive VOI, it abstains and requests human review.

#### How evidence is shared across thousands of cases

Each vulnerability is represented by a fault signature (s_i), a field embedding (h_i), and a contract set (K_i). Two cases can share evidence only when their signatures are sufficiently close and their contracts do not conflict:

$$
\mathrm{share}(i,j)=
\mathbf{1}[\mathrm{sim}(h_i,h_j)>\tau_h]
\mathbf{1}[\mathrm{compat}(K_i,K_j)=1]
\mathbf{1}[s_i\approx s_j].
$$

This prevents the most dangerous shortcut: transferring a successful fix from one subsystem merely because the source text looks similar. The evidence graph records both positive and negative transfer. A failed transfer is valuable because it defines a boundary of the repair family.

The practical data structure is a bipartite graph. One side contains repair cases; the other contains tests, invariants, source regions, binary objects, and workloads. An edge means “this evidence constrains this case,” not “this evidence proves this case.” The graph supports triage by finding the smallest set of experiments that separates competing explanations.

#### Generated tests are boundary probes, not random fuzz

Random fuzzing is useful for discovery, but the strongest regression tests in this project came from model disagreement. Suppose a candidate passes all existing fixtures but has high uncertainty near a length boundary. The generator searches for $x^*$ maximizing disagreement:

$$
x^*=\arg\max_x \mathrm{Var}_{k\in\mathcal{E}}
\left[F_{\theta_k}(x)\right],
$$

where $\mathcal{E}$ is an ensemble of field models. The generated test is then promoted only if it is reproducible, minimized, and tied to a source-level explanation. In the refinement experiment, 115 new boundary states exposed all 27 apparent TIPC survivors. That outcome is stronger than a large count of random tests because it demonstrates targeted coverage of the uncertainty region.

#### Oracles and intent

An oracle is a statement about what must remain true. We distinguish three kinds:

1. **Structural invariants:** object bounds, reference counts, lock ordering, and source-to-binary identity.
2. **Security invariants:** no out-of-bounds access, no privilege escalation path, no use-after-free transition, and correct rejection of malformed input.
3. **Semantic invariants:** valid inputs retain their expected output, ordering, accounting, and protocol behavior.

The model proposes oracle candidates from prior repairs, but each oracle receives a provenance class: directly specified, mechanically derived, historically observed, or merely inferred. Only the first three classes can enter an acceptance gate. Inferred oracles remain review questions. This is how the system learns intent without pretending that historical correlation is a specification.

#### Confidence, disagreement, and the engineer question

Confidence is decomposed into calibration, coverage, and transfer confidence:

$$
C_{\mathrm{total}}=C_{\mathrm{cal}}\cdot C_{\mathrm{coverage}}\cdot C_{\mathrm{transfer}}.
$$

Even a 99.96% local probability can produce a low total confidence when coverage or transfer confidence is small. The engineer question is selected to maximize expected uncertainty reduction across the evidence graph:

$$
q_{\mathrm{human}}^*=\arg\max_q\sum_j w_j\,\Delta H_j(q),
$$

subject to the question being answerable, scoped, and independently checkable. An answer is first tested against the original repair's contracts. Only then can it be generalized, and even then only to cases whose family membership is proven.

#### What the experiments changed in our assumptions

Several assumptions were revised during the work. First, “more execution” is not automatically better: a single discriminating boundary state can outperform thousands of redundant tests. Second, mutation throughput is not vulnerability throughput; 3,072 candidates generated only a much smaller number of distinct behavioral outcomes. Third, a training winner is not a production optimization; reserved validation and stable controls are mandatory. Fourth, source and binary identity must be checked continuously because a perfect test against the wrong object is worthless. Finally, the model's inability to transfer safely across unfamiliar families is itself a result that should shape the architecture.

#### A proposed maturity ladder

The project suggests five maturity levels:

* **Level 0 — static inventory:** disassembly, symbols, source links, and hashes.
* **Level 1 — replayable evidence:** deterministic fixtures, contracts, and artifact manifests.
* **Level 2 — guided experimentation:** active test selection and mutation triage.
* **Level 3 — family intelligence:** calibrated transfer with fail-closed routing and independent review.
* **Level 4 — deployment assurance:** full-kernel workloads, hardware performance, long-horizon regression learning, and signed release evidence.

The current work is strongest at Levels 1–2 and exploratory at Level 3. It should not be described as Level 4 autonomous kernel repair. That boundary is not marketing modesty; it is part of the safety case.

#### Closing perspective

The long-term opportunity is to turn every repair into a durable scientific object: a source change, a binary field delta, a test-generating explanation, a set of preserved invariants, a performance record, and a known uncertainty envelope. The system then compounds knowledge without compounding mistakes. Its success criterion is not the number of patches emitted. It is the number of risky decisions converted into small, replayable, independently reviewable experiments.
