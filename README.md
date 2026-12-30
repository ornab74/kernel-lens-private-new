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

$$
\tau(B,x,e)=(c,m,s,p,o),
$$

where (c) is control flow, (m) memory events, (s) synchronization, (p) privilege and externally visible effects, and (o) outputs. The execution field is

$$
\Phi(B)=\{G_c,G_d,G_m,G_s,G_p,H\},
$$

with attributed graphs and provenance hash set (H). A repair (r) maps (B_0) to (B_r). Acceptance is fail-closed:

$$
\operatorname{accept}(r)=1 \iff V_{sec}(B_r)\land V_{inv}(B_r)\land V_{prov}(B_r).
$$

The three predicates respectively establish removal of the targeted fault, preservation of legitimate behavior, and correspondence between reviewed source, configuration, and tested binary.

An inference surface models field differences:

$$
\Delta\Phi=F_\theta(\Phi(B_0),\Phi(B_r),x,e),
$$

with uncertainty (u_\theta). Running it backwards selects the next query by expected information gain per cost:

$$
q^*=\arg\max_q \frac{\mathbb{E}[H(Y\mid D)-H(Y\mid D,q)]}{C(q)},
$$

where (Y) is the repair decision, (D) existing evidence, (H) entropy, and (C(q)) compilation, boot, sanitizer, and review cost. The model recommends tests; it never manufactures evidence.

### 2. Learning repair intent

Each validated repair is stored as

$$
z_i=(\Phi(B_i),r_i,\mathcal T_i,\mathcal O_i,y_i),
$$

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

$$
\max \; \mathbb E[\text{risk reduction}]-\lambda_1\text{execution cost}-\lambda_2\text{review cost}-\lambda_3\text{false confidence},
$$

subject to the fail-closed safety constraints above. Binary execution fields can make repair evidence more searchable and experiments more selective, but they do not replace engineering judgment or independent verification.

### Extended research note: from traces to a scientific operating system for repair

#### Why “binary behavior” needs a field model

Traditional binary analysis asks what instructions exist. Security repair asks a harder question: what changes in the machine's behavior if one instruction, predicate, length check, or memory transition is changed? The answer depends on path reachability, allocator state, packet shape, concurrency, privilege, compiler lowering, and the environment in which the binary executes. A flat disassembly cannot preserve all of those dependencies.

We therefore treat a binary as a field over several coupled spaces. Let (v) be an instruction or basic block, (e) an environment, and (x) an input. A field value can be written as

$$
\mathcal{F}(v,x,e)=\big(\rho_v,\mu_v,\chi_v,\pi_v,\omega_v\big),
$$

where (\rho_v) is reachability, (\mu_v) memory behavior, (\chi_v) control and data dependencies, (\pi_v) privilege/system effects, and (\omega_v) externally observable output. The field is not a single tensor; it is a typed, versioned collection whose edges preserve causal explanations.

This representation makes a repair a field perturbation rather than a textual diff:

$$
\delta_r(x,e)=\mathcal{F}(B_r,x,e)-\mathcal{F}(B_0,x,e).
$$

The desired perturbation is sparse: it should remove the vulnerable behavior while preserving unrelated behavior. A useful objective is therefore

$$
J(r)=\underbrace{L_{\mathrm{fault}}(r)}_{\text{remove violation}}
+\lambda\underbrace{L_{\mathrm{drift}}(r)}_{\text{preserve invariants}}
+\gamma\underbrace{L_{\mathrm{uncertainty}}(r)}_{\text{avoid unsupported claims}}.
$$

The third term is essential. A system that is uncertain but explicit is safer than one that silently converts missing coverage into confidence.

#### The inference surface as a controlled approximation

Directly executing every kernel candidate over every possible input is impossible. The inference surface approximates the relationship between source transformation, binary field, and test outcome:

$$
P(Y\mid B_0,B_r,x,e,D)=F_\theta\big(\Phi(B_0),\Phi(B_r),x,e,D\big),
$$

where (D) is the accumulated evidence set and (Y) includes security, compatibility, and performance outcomes. The system never treats (P(Y\mid\cdot)) as proof. It uses it to decide which measurement is most valuable next.

For a candidate query (q), define the value of information:

$$
\operatorname{VOI}(q)=\mathbb{E}_{a\sim P(a\mid q,D)}
\left[\min_r R(r\mid D)-\min_r R(r\mid D,a)\right]-C(q),
$$

where (a) is the observed answer, (R) is residual decision risk, and (C(q)) is execution plus review cost. A backward-running inference surface chooses the query with maximum positive VOI. If no query has positive VOI, it abstains and requests human review.

#### How evidence is shared across thousands of cases

Each vulnerability is represented by a fault signature (s_i), a field embedding (h_i), and a contract set (K_i). Two cases can share evidence only when their signatures are sufficiently close and their contracts do not conflict:

$$
\operatorname{share}(i,j)=
\mathbf{1}[\operatorname{sim}(h_i,h_j)>\tau_h]
\mathbf{1}[\operatorname{compat}(K_i,K_j)=1]
\mathbf{1}[s_i\approx s_j].
$$

This prevents the most dangerous shortcut: transferring a successful fix from one subsystem merely because the source text looks similar. The evidence graph records both positive and negative transfer. A failed transfer is valuable because it defines a boundary of the repair family.

The practical data structure is a bipartite graph. One side contains repair cases; the other contains tests, invariants, source regions, binary objects, and workloads. An edge means “this evidence constrains this case,” not “this evidence proves this case.” The graph supports triage by finding the smallest set of experiments that separates competing explanations.

#### Generated tests are boundary probes, not random fuzz

Random fuzzing is useful for discovery, but the strongest regression tests in this project came from model disagreement. Suppose a candidate passes all existing fixtures but has high uncertainty near a length boundary. The generator searches for (x^*) maximizing disagreement:

$$
x^*=\arg\max_x \operatorname{Var}_{k\in\mathcal{E}}
\left[F_{\theta_k}(x)\right],
$$

where (\mathcal{E}) is an ensemble of field models. The generated test is then promoted only if it is reproducible, minimized, and tied to a source-level explanation. In the refinement experiment, 115 new boundary states exposed all 27 apparent TIPC survivors. That outcome is stronger than a large count of random tests because it demonstrates targeted coverage of the uncertainty region.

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
