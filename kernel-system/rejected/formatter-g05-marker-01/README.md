# Rejected fifth group in the formatter experiment

The recorded policy prescribes five fresh boots per group. The original fifth group stopped when the reference boot failed the control interval check. The reference process finished every workload. Its first counter interval reported 918,969,323 userspace events and 2,152,254,925 kernel events for a control lasting 2,146,066 virtual nanoseconds. The allowed userspace interval is 100,000 through 500,000. At two virtual nanoseconds per instruction, the sum also exceeds the duration bound by a wide margin. Several following application intervals recorded fewer than one million userspace events.

The [transcript](group-05-base/serial.txt), [counter output](group-05-base/counters.csv) and [runner log](run.log) show the mismatch. These observations do not establish its cause. The failed boot produced no accepted trial record.

We excluded **all four submitted guests** in this attempt. Submission stopped before the fifth guest started. The replacement uses all five builds in the original order, starting with `reportpair`, then `base`, `digits`, `pairwrite` and `stack`. The other groups remain unchanged. Only the complete replacement group contributes to comparisons and model fitting.

The [locked forecast](../../models/formatter-transfer/forecast.json) has SHA-256 `42cc3d5347b0ab647d86962a21e8ecc4a8ff7679fcdf3ef45a1164758c0de945`. The same inputs, runner, compiler outputs, forecast and counter checks apply throughout. To verify the original evidence, run `sha256sum -c SHA256SUMS` in this directory.
