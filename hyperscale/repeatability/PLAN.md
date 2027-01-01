# Does the early two-vCPU stall recur?

This is a **post-incident** investigation registered after one failed
Linux 6.12.123 `digits-bf` audit and one successful retry. Both are
in the [primary record](../unseen/ATTEMPTS.md). Neither is a sample
here. The initial guest reported RCU stalls before its first
`LENS BOOT` marker. We cannot tell from that trace whether the failure
is specific to an image, the emulator, or scheduling conditions.

Restore the exact clean and `digits-bf` images from the published
archive. Run **30 pairs** of fresh two-vCPU, 512 MiB correctness
guests, one guest at a time. Use the same audited initramfs, fresh
disk snapshots and independent swap disks. Make the clean image first
in fifteen pairs and second in fifteen, assigning order by a fixed
hash. Register image, execution, validation and allocation hashes in Git
before the first boot. Each slot has exactly one attempt. A timeout or
failed contract is an observation. Never replace it. This experiment
does not change the original acceptance criteria or any model fit.

Here the operational endpoint is **completion of the entire audit
within 240 host seconds of QEMU execution**. This deadline is specific
to the repetition study. It is shorter than the original 3,600-second
timeout. Require the full 35-job contracts, memory and swap verification,
guest identity and raw log checks. Record whether a boot marker appeared,
whether an RCU stall message appeared, any timeout and the paired
completion table. Report time to completion only for successes. A slow
guest is a deadline miss even when no stall message appears.

If a cohort has zero failures in $n$ attempts, report the illustrative
one-sided 95% binomial upper bound

$$
1-0.05^{1/n}.
$$

For 30 observations this is about 9.5%. The calculation assumes
independent trials with a common failure probability. Successive
guests on one shared host can violate that assumption. The actual
observations, order and pairing take priority. A clean replay cannot
rule out rare failures or demonstrate that the original workload,
resource contention and timer behavior were reproduced. Leave the
original lab gate closed and the cause unresolved.
