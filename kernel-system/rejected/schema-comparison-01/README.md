# A different /proc layout across configurations

The initial cross-configuration device comparison halted on the digest of ordered `/proc` field names. No device workload was repeated to get a different answer. The [original serial output](../../logs/hardware/broadbase/serial.txt) was retained. Each configuration got its own [independent probe](../../guest/schema-init) and both probes reproduced the original digests.

The [field comparison](../../analysis/contracts/comparison.json) reconstructs the additional fields from the configuration choices and the Linux release. The wider build adds an MPTCP header with 75 names and eight memory counters. The original 203 entries remain in the same order. Every other checked result, the runtime, firmware and emulator must match. All comparisons between builds with the same configuration still require exact equality of the original fingerprint.

The probe was developed after observing this mismatch. It is an explanation of a known configuration difference. It is not evidence that the model inferred the expected fields without oversight.
