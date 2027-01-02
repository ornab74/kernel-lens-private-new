# Can the model learn native action layout?

The first model in [predict.py](predict.py) knows how to encode individual
instructions. Its caller in [writer.py](writer.py) decides which instructions
to use, in what order. This follow-up tests whether supervised learning can
also absorb that part of the work.

## Target

Learn to write directly from bounded typed actions. The new inference path
may know the calling convention, operand types, state slot offset, action
boundaries, the order in which to concatenate predictions, and how to
calculate relative references. No operation-specific instruction selection,
hand-coded opcodes, prewritten application skeletons, application addressing
patterns, native training templates per application, or searches for a
similar program at inference. Require a separate whole-image checker. Keep
the prebuilt service library, fixed startup sequence and ELF container
visible in the accounting.

## Method and falsification

* Use the original instruction selector and GNU assembler only as teachers
  for isolated, synthetic actions. Ignore all applications, requests and
  evaluations while fitting. Vary one operand at a time. Infer affected
  byte intervals by aligning common prefixes and suffixes. Estimate the
  width and bytes of each interval as an affine function of typed operand
  bits. Learn constant pieces as intercepts. Use the known ABI for position
  and alignment. Do not require the fit to discover the ABI.
* Reserve combinations of operand types, including simultaneous changes at
  multiple positions, for testing. Test against freshly assembled teacher
  output. Report overall exact-byte agreement, disjoint signature counts
  and coverage by operation. Do not count fixed pieces seen in training
  as novel instruction discovery. Fail on any difference.
* Regenerate the 16 existing programs, byte for byte. Require the
  independent static reader, the behavior suite and the compiler checks
  to keep passing. Only switch the default generator before the scored
  collection if those checks succeed. Keep the original teacher and
  first model runnable for comparisons and reproducibility.
* Later report end-to-end costs for both writers separately from the
  much larger cost of language inference. Measure the share of each file
  that is specific to the request. This is a restricted-code generation
  experiment, not a method to emit arbitrary machine code.
