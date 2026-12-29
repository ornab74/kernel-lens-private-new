# Changes to Linux 6.12.123

All local revisions in this experiment are dated 2026-12-24. The unmodified source is the Linux stable 6.12.123 tar archive. Keep that archive alongside this directory for the complete corresponding source.

| Artifact | Relative to upstream |
|---|---|
| `patches/targeted.patch` | Appends built-in sorting helpers in `lib/sort.c` and two prototypes in `include/linux/sort.h`. No existing production caller is switched. |
| `patches/evidence.patch` | Adds the shared KUnit suite and its `lib/Makefile` entry. |
| `patches/target-tests.patch` | Adds a separate suite for the optional entry points. Applies after the shared test patch. |
| `patches/ascending.patch` | Earlier experimental ascending check in the default sort. |
| `patches/monotone.patch` | Earlier experimental forward and reverse check. |
| `patches/guarded.patch` | Earlier experimental check with an extra midpoint probe. |
| `patches/adaptive.patch` | Earlier experimental default check that can handle one displaced element. |
| `tools/boot_profile.py` | Produces temporary, single-vCPU aggregate instrumentation for the two diagnostic runs. It is absent from the nine shipped images. |

Only one algorithm patch applies to a given tree. The test image named `original` uses the unmodified sort plus the shared suite. The builds ending in `_o2` have a local compiler flag for `lib/sort.o` only. The source snapshots in `src/` are the matching complete edited files or their unchanged starting versions. Scripts in `tools/`, the offline explorer in `web/` and the model experiments accompany the changes.

The Linux sources and binaries retain their existing notices and license terms. See `COPYING`, `LICENSES/` and the individual source files. New lab code is available under GPL-2.0-only. The software is provided without warranty.
