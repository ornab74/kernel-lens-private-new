# A second kernel experiment

Use the six reference Linux images, QEMU counter, guest privilege drop,
host CPU pinning, policy lock, application-level validation and message
accounting of the [initial study](../kernel/PLAN.md). This new experiment
is restricted to local telemetry. Its generated 10-instruction policy must
match the published decisions of the original 19-instruction policy.
Compare both against userspace validation alone. Include all three arms
under both single and batched I/O.

Retain the seven unsigned test mixes and add the four contiguous groups of
4,096 requests in the Nginx input log. For the latter, the device is 1, the
event is a one-based index into the eight sorted route names, version is 1,
the level is the HTTP status class plus 1 and the reserved byte is zero.
Include a unique serial and the original access log line with zero padding.
The rule selecting levels 5 through 7 therefore implements an error-only
subscription to this log stream. Verify it independently against status
codes of 400 and above. These are replays of local server output wrapped
as telemetry. Timing excludes reading HTTP requests or running Nginx.

For each release perform 12 guest boots. Rotate which arm comes first
and reverse the rotation direction after six. Change the order of the
11 input groups each run. Execute 66 workload intervals between two
empty controls in each boot. Check every delivery count and retained
record. The same executable serves all arms in a boot. Store every CSV
and serial transcript. Reject any failed control or comparison. If the
schedule must change, retain unsuccessful observations separately.
Time the native host only after all guest runs, six warm-up rounds and
48 retained rounds. Do not run other compute-intensive lab jobs during
host collection.

The primary comparison is the short versus original policy on the Nginx
error stream using single-message I/O. Sum the four input windows in each
round **before** forming a ratio. Also publish all unfiltered baselines,
every artificial mix, and both I/O methods. Report median paired percent
change as 100 times candidate divided by baseline minus 100. For guests
use release medians across boots, then the median of six release medians
and the full range across releases. For the host use a 20,000-resample
circular block bootstrap of the median, blocks of six whole rounds and a
fixed seed of 216238. The intervals describe local repetition only.
A claim of lower overhead relative to the old policy requires both a
negative median kernel instruction change on every release and a negative
upper 97.5th percentile for the host-time change. The separate comparison
with no kernel filter determines whether there is an absolute saving.
