# Measurement attempts and recovery

## Linux 6.12.123 applications, block 4, slot 4

The first attempt at `pair-sv` in cycle 2 exited with status 1 in the
guest runner. The [original serial record](evidence/failures/6.12.123/applications/04-4-pair-sv.json.gz.8c369188ec4140c3)
ends in `LENS COMPLETE`. It shows success for the control and all seven
jobs. The expected output checks match the reference. The transcript
contains none of the runner's kernel failure markers.

The frozen collector preserved the serial log but discarded the temporary
counter stream. The detailed runner exception was truncated in the
console. We cannot determine the exact reason for the rejection. The
previous lab also recorded [invalid measurement boundaries](../../kernel-system/rejected/marker-intervals-01/README.md).
That history alone cannot diagnose this guest. No valid observation
was available for this slot. It contributes no measured value to a
score or an update.

The first collection left [19 complete records](evidence/pre-retry-6.12.123-applications.json).
We preserved their digests before resuming. Only the missing slot and
the four unstarted slots in block 6 were eligible to run. The same
control, build, job suite, assignment, emulator, counter and acceptance
checks apply. The first study's registered quality gate stays **failed**
even if the replacement succeeds. Verification of individual kernel
tests and eligibility for shadow use are separate questions.

After [publishing the 19 digests and the rejected transcript](https://github.com/ornab74/kernel-lens-private-new/commit/a9a8475),
the resumed collector verified those records and ran the five open
slots with up to three workers. All five passed, completing 24 accepted
application measurements on 6.12.123. All 19 existing records matched
their original digests after recovery. The [release replay](../release.py)
checks them again and counts the rejection separately.

## Linux 6.12.123 two-vCPU correctness check, `digits-bf`

The QEMU process exceeded the original 3,600-second timeout. The
[failed boot transcript](evidence/failures/6.12.123/audit/digits-bf-audit.json.gz.ba23afb3522eced1)
reports repeated RCU stalls, delayed timer wakeups and a starved RCU
thread. The first reported stall is at guest time 25.013 seconds.
There is no `LENS BOOT`, `LENS READY`, job result or audit result.
The driver raised `subprocess.TimeoutExpired`. This is an observed
boot failure. The transcript cannot determine whether the cause is
the kernel, the emulator, scheduling on the host or an interaction.

We [recorded all 49 accepted digests and the missing slot](evidence/checkpoints/6.12.123/quality/01.json)
before another attempt. Keep the same kernel, two vCPUs, 512 MiB RAM,
guest checks and timeout. Only the uncompleted slot is open. A later
success cannot establish the reliability of this boot or clear the
failed gate. The [checkpoint verifier](../recovery.py) checks the
digests. The [publication order check](../timeline.py) also requires
the preserved observations and failed log to enter Git before the
new attempt.

After [publishing the checkpoint](https://github.com/ornab74/kernel-lens-private-new/commit/7f31d0e8d354c8e988c473935327eee67368ab31),
the single retry completed all 35 jobs, including verification of
24,576 pages in the separate memory check. All 49 earlier digests
still match. The 25 KUnit invocations each reported 153 passes and
one skip in 14 suites. The two failed attempts on this release
remain in the experiment record.

In a [subsequent follow-up](../repeatability/README.md), all 30
fresh pairs completed on the original and changed images. That
observation leaves the cause of the original stall unresolved.

## Linux 6.12.122 standard suite, block 8, slot 4

On `stock-bf` in cycle 2, the
[guest transcript](evidence/failures/6.12.122/standard/08-4-stock-bf.json.gz.53b94d2d4954461d)
has all 36 job results and `LENS COMPLETE`. The
[diagnostic record](evidence/diagnostics/53b94d2d4954461dea93c2f70bff42355432485b062628e8d002e77e8f0d9076.json)
has 36 counter rows, yet the first row contains 918,851,297 user
instructions. The tiny BusyBox control must have between 100,000 and
500,000. Replaying the original validator reproduces `marker interval
does not contain the expected control`. A count of the right number of
records is insufficient to establish correct alignment. No measurement
from this guest enters a score, model fit or replacement record.

The [pre-retry checkpoint](evidence/checkpoints/6.12.122/standard/01.json)
identifies the 42 accepted records and 108 open slots, including this
rejection and 107 unstarted slots. Resume with the same assignment,
images, runtime, counter and thresholds. This is a second release with
a rejected measurement. The failure on 6.12.123 lacked the necessary
counter evidence to establish whether it was the same problem.

## Linux 6.12.122 standard, block 23, slot 4

In cycle 4, `pair-sv` [finished its jobs](evidence/failures/6.12.122/standard/23-4-pair-sv.json.gz.b6d2526da84afc1d)
and the runner rejected the first control interval. The
[retained stream](evidence/diagnostics/b6d2526da84afc1dc36559ea2d087d3fdbeab94b112140766693fe4242d70605.json)
has all 36 rows but assigns 918,925,120 userspace instructions to the
control. The same validator rejected the earlier `stock-bf` attempt.
Neither run establishes the cause. Both failed guest measurements
remain excluded from fitting and scoring.

The [second checkpoint](evidence/checkpoints/6.12.122/standard/02.json)
preserves 119 accepted records, including the valid replacement at
block 8. The first 42 retained their original hashes. Only this failed
slot and 30 unstarted slots are open. Recovery uses the same frozen
configuration and acceptance rules.

After [publishing the second checkpoint](https://github.com/ornab74/kernel-lens-private-new/commit/830ae21),
the resumed collector completed all 31 slots. The 150 accepted guests
on this suite have distinct trial IDs. Every hash from the 42-record
and 119-record checkpoints still agrees. The four rejected attempts
across the two releases up to this point remain in the evidence.

## Retaining evidence of any later measurement failure

The [optional recorder](retain.py) launches the original collector in
a private scratch directory. While it runs, the parent keeps read-only
handles to its serial and counter files. It inspects the serial streams
only when the collector has already archived a failure. It reads a
counter stream only when the SHA-256 of the serial file matches a
rejected guest. No successful counter values are used for this purpose.
The recorder cannot admit a result or replace the collector's output.
If a guest fails before creating the files, the recorder may have no
additional evidence. The original exit status propagates to the caller.

We added this wrapper after the rejection. No locked collector,
measurement program or scoring rule changed. Use `unseen`, `transport`
or `forward` as the study name. Give the wrapper the scratch argument.
After `--` supply the remaining measurement arguments for the registered
destination. A replay in a custom destination can use the original
commands in the [reproduction guide](REPRODUCE.md).

```sh
python3 -B -m hyperscale.unseen.retain unseen --scratch "$work" -- \
    "$work/applications" --panel applications --release 6.12.123 \
    --images "$work/images-6.12.123" --workers 3
```
