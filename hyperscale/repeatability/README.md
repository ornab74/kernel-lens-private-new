# The earlier boot stall did not recur in 60 attempts

The first study saw a [two-vCPU Linux 6.12.123 audit stall](../unseen/ATTEMPTS.md)
on the `digits-bf` image. The original log contained RCU stall
messages before the first guest boot marker. A retry succeeded. We
registered a [separate paired follow-up](PLAN.md) to find out how
often the problem would recur on the same emulator and host.

We restored the reference and modified images by hash, fixed the
[order and identities](evidence/lock.json) before starting and ran 30
pairs of two-vCPU QEMU guests. Fifteen pairs started with each image.
Every slot allowed one attempt. The endpoint was completion of all
35 jobs, the memory and swap audit, boot identification and log
checks within 240 host seconds of QEMU execution. The original study
had used a longer timeout. Neither of its two attempts is counted here.

| Observed endpoint | Unchanged | `digits-bf` |
|---|---:|---:|
| Completed within deadline | 30 / 30 | 30 / 30 |
| Missing boot marker | 0 | 0 |
| RCU stall messages | 0 | 0 |
| Timeouts | 0 | 0 |
| Median seconds among completions | 47.73 | 47.33 |

All 30 pairs completed on both images. There were no discordant
pairs from which to estimate a difference in failure risk. These
times describe successful audits and include host scheduling.
They are not a kernel speed comparison.

For perspective, even with independent attempts and a constant
per-attempt failure probability, zero failures in 30 gives a one-sided
95% upper limit of $1-0.05^{1/30}$, or **9.50% per image**. The guests
share one host and workload, so that assumption may be optimistic.
The experiment cannot rule out intermittent stalls or distinguish
between kernel behavior, emulator behavior and host contention.
The original rejection and failed eligibility criterion stand.

[All attempts](evidence/trials) · [Results](evidence/results.json) ·
[Reproduction steps](../unseen/REPRODUCE.md#repeat-the-post-incident-boot-study)

To verify every saved attempt offline from the repository root, run

```sh
python3 -B -m hyperscale.repeatability.study verify
```
