# Beyond the five choices

The nearest training file can be just one byte away in the first experiment.
This second test will learn the bytes for individual steps in a pipe of
numeric filters and transformations, then write complete programs with
variable instruction lengths and unseen operands. The aim is to exercise
compositional generalization over a useful but deliberately limited input
language. This protocol is fixed before creating results.

An example is `column 2 | at least 64 | plus 63 | divide 64 | annotate`.
Read tab-separated records. Transform an unsigned 32-bit decimal column.
Print each surviving value, put it before its original record, count the
survivors or total the transformed values. Test with an actual Linux
symbol table and real log-derived numeric records. One requested change
should be able to move every following instruction in the stream.

* Train only with one arithmetic or selection operation per program.
  Use supervised alignment, a fixed runtime and least squares on native
  bytes including the encoded length of each operation. The writer can
  recognize phrases, validate bounds and iterate over requests. All
  numeric instruction operands in the generated operation stream must
  come through the fit. Treat separators, the machine ABI and fixed
  startup as human-designed structure.
* Generate native files for at least 2,048 distinct test programs with
  2 to 128 operations, reserving all test chains and their operation
  arguments from the fit. Include very short, very long, rejected and
  zero-survivor cases. Report how many predicted files exactly match
  the intended result and how far they are from the nearest training
  binary. Count actual data-dependent operation coverage separately
  because early rejection can make later steps unreachable.
* Exercise all predicted programs on fresh records, including 0 and
  4294967295, against a separate behavioral reference. Use deliberate
  pass-through chains as well as selections so long programs really
  reach their last instructions. Preserve per-program comparisons.
* Decode a standalone C file from each recognized instruction sequence
  with no generator or prompt available to the reader. Compile and run
  the recovered sources separately as an additional check. Use both
  GCC and TinyCC. Record any discrepancy, including a compiler failure.
* Publish the native writer before the evaluation results and use
  different seeds for training and evaluation. Keep the first writer
  and its measurements unchanged. Benchmark both approaches under a
  separate registered timing schedule.

This is a constrained learned code generator. Known encodings and a
hand-written runtime make an exact linear solution possible. A conventional
encoder is an important comparator. General-purpose software synthesis
and reconstruction of arbitrary binaries are outside this experiment.
