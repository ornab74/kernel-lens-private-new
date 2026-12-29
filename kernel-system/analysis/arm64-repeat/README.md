# Verifying the wider Arm64 baseline

The [first build](../../logs/armplus-build.log) produced the stored [image and index](../../builds/armplus/build.json). Its console session ended after indexing and before copying the constituent lists for loadable modules. The kernel, its binaries, the workload records and the predictions made from that build stayed in the lab.

The [second build log](build.log.gz) comes from an empty object tree at the same logical path. The release files, Arm64 configuration, tools and build identity were unchanged. This was a same-path repeat. It did not test relocation.

Before taking any constituent lists from the repeat, the runner compared the hashes of the configuration, boot image, unstripped kernel and every module path and SHA-256 value against the first build. [The transcript](transcript.log) records those checks. “Module digests” is the digest of the path-to-SHA-256 map in canonical JSON. The first pass left 11 generated inputs to resolve. The following pass identified and archived all 11. There are 4,885 component references across 1,998 modules.

The repeat shares the original build's record. It contributes no new training rows or workload measurements. The reporting patch was then applied to a fresh working copy of the affected files to build `armplusstack`, a distinct kernel.

Verify the two transcripts with `sha256sum -c SHA256SUMS` in this directory. The full lab verification checks the recorded module closure against the stored inputs. The debug archive is needed to check the unstripped kernel bytes.
