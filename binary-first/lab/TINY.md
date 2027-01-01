# A lower-overhead compiler baseline

GCC launches a larger toolchain than the direct writers. A fast
single-process compiler is a stronger test of a claim about saving
creation time. This extension follows a successful TinyCC smoke build
of [one example](example/pixel.c) and precedes all timing measurements.
It leaves both earlier timing protocols intact.

## Fixed sample and comparisons

Exclude the 32 tasks in [the earlier timing sample](TIMING.md). Sort
the remaining four-operation holdout functions by SHA-256 of
`proof-tiny-confirmation/` followed by the 256-byte response. Take
the first 128. These are fresh timing tasks. Their model predictions
and functional outcomes have already been evaluated.

Use five new-process paths. The direct methods receive complete response
tables. TinyCC receives preconstructed C on standard input, a reusable
stream object and `-nostdlib -static`. It compiles and links in a single
invocation. All setup, including creating the source string and entry
object, happens before timing.

| Method | Variable content |
|---|---|
| `tiny` | Scalar arithmetic C, recovered from the known training grammar |
| `tiny_table` | A C function indexing a constant 256-byte table |
| `learned` | The causal writer followed by the join if it declines |
| `join` | Exact composition in a standalone native writer |
| `factory` | Standalone native table specialization |

Use five rounds, a fixed hash randomization of tasks and methods,
one warm-up per method and the [standalone writer](WRITERS.md)
measurement boundaries. Keep the same fixed 437,552 validation bytes,
memory-backed storage, single pinned CPU and idle kernel guests.
Store every elapsed time, file size and file digest. A table compiler
can produce different machine instructions from the table writer.
The equivalence requirement is identical output.

## Claims

The primary comparison is `learned` against `tiny` for creation **through
validation**. A positive finding requires the entire two-sided 95%
paired bootstrap interval for the median ratio to exceed one. A ratio
above one favors the first method. Also compare `join` against `tiny`,
`factory` against `tiny_table` and `learned` against `join`. Report
creation-only ratios alongside totals. Use 10,000 resamples of 128
whole task medians. Show both directions of paired performance. No
second timing run is selected if a comparison fails.

For a separate indication of execution cost, take three randomized
rounds per method and task using the last generation round, eight
copies of the same raster and the file-based boundaries of
[the existing throughput study](TIMING.md). Verify every output.

Use the Debian 13 amd64 package
`tcc_0.9.27+git20200814.62c30a4a-2_amd64.deb`, SHA-256
`957d1607516de7f4c968193b8d89f0df535046c0f793c561aebebacf6846b2d3`.
The archive hash was verified against the signed Debian package list.
The extracted executable has SHA-256
`82e482e5d92f3393d88be16c61eb658658208875194ba571481ffa9d9d868c3d`.
No compiler binary is bundled. Rechecking the published calculations
does not require TinyCC.
