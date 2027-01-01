# Kernel Lens artifacts

The [main branch](https://github.com/ornab74/kernel-lens-private-new) contains the source and the [handoff](https://github.com/ornab74/kernel-lens-private-new/blob/main/HANDOFF.md). This branch holds large, immutable files in 32 MiB parts. Each part and the complete file have SHA-256 digests in [manifest.json](manifest.json).

From a regular clone with the main branch checked out, run the following commands.

    git fetch origin artifacts:refs/remotes/origin/artifacts
    python3 restore.py --list
    python3 restore.py --group source

## Available files

| Destination | Group | Bytes | SHA-256 |
|---|---|---:|---|
| kernel-lab/linux-6.12.123.tar.xz | source | 149272836 | 392e4f76ff9c70efabf4dc6d35ed340934b8b8c58e1c02fe8e19c53d842d37d5 |
| kernel-system/linux-6.12.123.tar.gz | source | 250708021 | 3cff9c72a80503f9a7ba546794b72705d31a0e81578b13a237983b9f38432d30 |

## Linux workload transfer study

The [experiment guide](https://github.com/ornab74/kernel-lens-private-new/tree/main/hyperscale/unseen) documents the sources, build options, forecasts and checks. Each image delta reconstructs a verified Linux boot image using the historical base in the main branch. The source for Linux 6.12.123 is in the source group. The GPL-2.0-only edits and build recipes are on the main branch.

In a regular clone on the main branch, restore the desired group.

    python3 restore.py --group field-6.12.100
    python3 restore.py --group field-6.12.122
    python3 restore.py --group field-6.12.123
    python3 restore.py --group field-6.12.124
    python3 restore.py --group field-6.13.12
    python3 restore.py --group field-6.14.11
    python3 restore.py --group field-source
