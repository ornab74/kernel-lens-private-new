# Kernel experiment schedule

The development pilot used the old Linux 6.12.123 base, one guest boot
and an unreported host timing pass. That image is excluded. This schedule
precedes measurements on the six verified stock reference kernels. All
numbers measure named workloads on unchanged kernels. No new Linux image,
host-wide control or disk installation is involved.

## Panel and controls

Boot each reference version eight times. Use the same one-vCPU QEMU TCG
command with instruction counting, no external devices for storage or
networking, and a deterministic initramfs. Reuse the project's QEMU
plugin. Only its supervisor marker at 0x26000000 toggles collection.
Count every executed guest instruction, classifying the high address
half as the Linux kernel and the low half as userspace. Reject an
unexpected marker count, a noisy empty interval, an unsuccessful worker,
a differing output file or a failed filter check. Preserve the raw console
transcript and counter CSV. Each image is a fixed experimental condition.
Repeated boots of one image are repeatability tests.

The supervisor drops supplementary groups and switches to uid and gid
65534. A separate child tests the generated 15-instruction seccomp policy
using /dev/null. Confirm stdin reads and stdout writes work. Require EPERM
for getpid, getuid, reading stdout, writing stdin, close(-1) and inspecting
stdin flags. The applications also check installation before reading data.
This is a functional check of a narrowly scoped policy. Resource limits,
input authenticity and broad system security require additional controls.

Run the four application examples with only their 4 KiB or 64 KiB buffer
choice varied. Each pair contains one training configuration and one
held-out configuration. Alternate order within each application across
boots. Include fork, descriptor setup, exec, the application's seccomp
installation, its work, exit and waiting. Open input and output files and
compare all output bytes outside the interval. Also measure the two new
TSV queries without attributing any speedup to them. Each boot starts and
ends with an empty interval.

## Admission and I/O

Offer 4,096 deterministic 256-byte records per interval to a private
nonblocking AF_UNIX datagram pair. The test mixes round rejection rates
of 0, 10, 25, 50, 75, 90 and 100 percent to whole records. Each mix has
fixed shuffled positions and uses the same bytes across arms. Each body
contains a sequence number. The first eight bytes implement the exact
published telemetry example. These are synthetic messages. Never treat
them as real incidents or as independent timing samples.

Compare a single-message send/receive loop and sendmmsg/recvmmsg, each
with and without the model-generated classic BPF program. Each sends up
to 16 records before draining. Count socket creation and closure, filter
attachment and locking when applicable, and a second userspace schema
check on every delivered packet. Exclude fixture loading and the final
comparison. Require expected delivered counts and identical retained
bytes in order. Rotate rate and arm order, alternating rotation direction
in blocks of four. Control for the benefit of batching by keeping
the same I/O method on both sides of every filter comparison.

For the native host, run four warm-up rounds then 40 timed rounds on one
pinned processor with the same C harness and CLOCK_MONOTONIC_RAW. Include
all raw times and exclude exactly the four warm-up rounds. No guest
benchmark or compiler workload will be scheduled alongside that test.

## Analysis

For each workload report the median paired fractional change
`100 * (candidate / baseline - 1)` with smaller values preferred.
Show both kernel and total guest instruction counts, as well as native
host elapsed time for telemetry. Compare 64 KiB with 4 KiB, filtering with
no filtering under each I/O method, and batching with single I/O without
filtering. Also show the combined change. Keep all rates, even those where
work increases. Summarize guest results as the median of six release
medians and publish each release's result and range. Summarize uncertainty
of the host median with a paired moving-block bootstrap (circular blocks
of four rounds, 20,000 draws with a fixed seed). These intervals describe
this run only. Do not extrapolate to production or to an unknown traffic
mix. Treat zero invalid packets as a mandatory cost control.

Generate the schedule with the source, data, model and image hashes
before starting the run. A failed check invalidates the affected
measurement. Preserve any failed records and document any revised plan.
Reruns go into separate output directories.
