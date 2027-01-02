# A third experiment on real table queries

In [the second host study](../wide/results.json), the revised native
TSV programs lost to GCC in 15 of 16 primary comparisons. We know
those timings and examples. The next revision targets the cost of
locating variable-length fields and printing unsigned decimal values.
The objective is a lower median execution cost on the original 16
queries while preserving every contract and all worker restrictions.

## Scope

Keep the sequence model, unsigned operation semantics, 4,608-byte
image size and frozen application examples. Form training files with
a checked vector field scan and faster decimal conversion. Add two
final operations, `stats` (count, sum, minimum and maximum of survivors)
and `histogram` (sorted frequencies for values 0 through 65,535). Both
process an arbitrarily long stream, bounded by checked 64-bit counters.
Require exact behavior on inputs that span read boundaries and include
no surviving records. Choose bounded storage and reject an out-of-range
histogram key before emitting any frequencies. The C reader must verify
the entire file and preserve the earlier C code on the original modes.

## How to check

Freeze the writer and its training data before executing the panel.
Repeat all 4,096 held-out queries. Use the original interpreter and
the two existing sets of C rebuilds when the recovered C body is
identical. Run both compilers on the new modes. Include real tables,
long names, missing fields, high bit bytes, all 65,536 bins, large
inputs, output errors and invalid requests. Count these tests
separately from program predictions.

## How to measure

Retain all 21 table tasks from the second host experiment and add a
panel drawn from the larger Linux `broadbase` symbol index. Freeze
the additional queries, expected output hashes, implementation hashes
and comparison order before collecting times. Reuse the same input for
each member of a pair. Compare second versus third generation on the
original language and compare the third against both GCC and TinyCC on
the full set. Use the same CPU, system call restrictions and executable
tmpfs for every method. Replay a mix of both fast and slow prompts.
Publish unfavorable results. These are local program comparisons and
do not measure a kernel modification or arbitrary program synthesis.
