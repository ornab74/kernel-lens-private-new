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
| Applications | 7 | −6.155% | −0.666% |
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
