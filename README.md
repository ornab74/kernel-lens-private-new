# Kernel Lens

This project measures Linux 6.12.123 changes in isolated QEMU guests and traces known binaries to matching source files. It grew out of a question about learning from one change while other decisions are still waiting.

**[Continue from the latest checkpoint](HANDOFF.md)** · **[Full systems guide](kernel-system/README.md)** · **[Measurement methods](kernel-system/METHODS.md)** · **[Results](kernel-system/REPORT.md)**

## Start here

1. Open [Workload-Results.html](kernel-system/Workload-Results.html) locally in a desktop browser. Select a workload and compare its paired instruction counts. The page works offline.
2. To try the smaller end-to-end example, open [Kernel-Lens.html](kernel-lab/Kernel-Lens.html) and choose [the targeted kernel](kernel-lab/bin/targeted/bzImage) in **Identify binary**. No installation, boot or module loading is required.
3. For the wider experiment, read the [kernel guide](kernel-system/README.md). The [handoff](HANDOFF.md) records which builds have been measured, which reports have been regenerated and which work remains.

The tool matches recorded hashes, uses compiler location records and ranks possible source locations when a prior label is missing. It can abstain. It cannot recover the original source of an arbitrary binary. Only verified locations become navigation links.

## What the wider experiment measured

The wider x86-64 comparison pairs `broadopt` with `broadbase`. It combines three reporting changes with profile-guided compiler decisions. The figures below are median changes over seven matched groups per suite. Negative values mean fewer guest instructions.

| Suite | Workloads | Kernel | Including userspace |
|---|---:|---:|---:|
| Main workloads | 35 | −7.472% | −1.749% |
| Applications | 7 | −6.155% | 
| Node Exporter | 3 | −11.325% | −0.822% |
| PostgreSQL | 4 | −5.679% | −0.761% |

[Per-workload results](kernel-system/results/wide-workloads.csv) and [all paired counts](kernel-system/results/wide-workload-pairs.csv) preserve individual outcomes. Guest instruction counts do not establish wall-clock speedups on hardware. The project inventories the Linux release. Only selected architectures, configurations and executed paths have measurements. Treat all patches as research candidates requiring review.

## Project map

| Directory | What to open |
|---|---|
| [kernel-system](kernel-system/README.md) | Workload harnesses, versioned models, source patches, tests and evidence |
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

For binary (B), input/workload (x), and environment (e), define a trace

\[
\tau(B,x,e)=(c,m,s,p,o),
\]

where (c) is control flow, (m) memory events, (s) synchronization, (p) privilege and externally visible effects, and (o) outputs. The execution field is

\[
\Phi(B)=\{G_c,G_d,G_m,G_s,G_p,H\},
\]

with attributed graphs and provenance hash set (H). A repair (r) maps (B_0) to (B_r). Acceptance is fail-closed:

\[
\operatorname{accept}(r)=1 \iff V_{sec}(B_r)\land V_{inv}(B_r)\land V_{prov}(B_r).
\]

The three predicates respectively establish removal of the targeted fault, preservation of legitimate behavior, and correspondence between reviewed source, configuration, and tested binary.

An inference surface models field differences:

\[
\Delta\Phi=F_\theta(\Phi(B_0),\Phi(B_r),x,e),
\]

with uncertainty (u_\theta). Running it backwards selects the next query by expected information gain per cost:

\[
q^*=\arg\max_q \frac{\mathbb{E}[H(Y\mid D)-H(Y\mid D,q)]}{C(q)},
\]

where (Y) is the repair decision, (D) existing evidence, (H) entropy, and (C(q)) compilation, boot, sanitizer, and review cost. The model recommends tests; it never manufactures evidence.

### 2. Learning repair intent

Each validated repair is stored as

\[
z_i=(\Phi(B_i),r_i,\mathcal T_i,\mathcal O_i,y_i),
\]

where (mathcal T_i) is its tests, (mathcal O_i) its invariants, and (y_i) its validated outcome. A family embedding (h_i=f_\theta(\Phi(B_i),\text{source context},\text{fault signature})) supports evidence retrieval. Similarity shares candidate evidence only; it does not prove shared intent. Reuse therefore requires a registered family, matching source contracts, and an observed fault.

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

\[
\max \; \mathbb E[\text{risk reduction}]-\lambda_1\text{execution cost}-\lambda_2\text{review cost}-\lambda_3\text{false confidence},
\]

subject to the fail-closed safety constraints above. Binary execution fields can make repair evidence more searchable and experiments more selective, but they do not replace engineering judgment or independent verification.
