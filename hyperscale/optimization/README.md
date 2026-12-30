The search uses 64 masks for each of two single-digit fast paths: 4,096 parameter pairs. Zero and full masks are included. The unmasked fieldmix routine is a separate canonical comparator, not a new discovery.

`search.py run` freezes source, inputs, compiler and model settings. Literal variants compile in forward/reverse order. Each layout and an ASAN/UBSAN runtime-mask dispatcher compares 4,096 buffer/count states for every candidate and the exact canonical reference. Successful oracle states also match snprintf. num_to_str stays noinline/noclone to preserve its kernel translation-unit boundary.

Three training groups per layout give each candidate three original-first and three candidate-first observations. The winner is locked before reserved timing. Eight heldout groups per layout complete two Williams cycles using unchanged, repeated-original, canonical and winning implementations. Host CPU timing replays previously recorded guest counters; it is not native kernel throughput. ALLOW-HOLDOUT.json marks the window without other lab compilation or measurement.

Winner eligibility requires median improvement above one percent and no case regression above five percent versus original or canonical. Otherwise exact canonical fallback ID -1 remains an experimental kernel candidate. A nonnegative winner, including masked 4095, emits its exact literal body. The original compile-only attempt and two corrected benchmark flaws remain in rejected-canonical-01.

The frozen tree uses depth 8, minimum leaf 8, seed 20261231 and a mask-hash holdout. Inputs are mask bits and compiled-code size/instruction/branch/call counts. Zero and training mean share the same targets. Serialized predictions must match. This is same-family extracted-helper cost interpolation.

SELECTION.json binds the complete three-file patch. Kernel adoption requires independent source checks, KUnit and fresh workload measurements. Passing source configurations are not thousands of accepted efficiency improvements.
