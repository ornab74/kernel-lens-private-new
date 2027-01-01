# Linux 6.12.100 measurement attempts

## Standard suite, block 11, slot 4

The reference guest in cycle 2 [finished its workload](evidence/failures/6.12.100/standard/11-4-reference.json.gz.876d373ddf4ac1a5).
The runner rejected the control interval. The [retained counter
stream](evidence/diagnostics/876d373ddf4ac1a54a5ad1a92095a138034f59f729097a6df0ddbc0fabc55f2f.json)
has 36 rows and assigns 919,187,348 userspace instructions to the first
interval. We excluded the entire attempt. The symptom resembles that
seen on [two other guests](../unseen/ATTEMPTS.md), but these records do
not establish why it happened.

The [first recovery checkpoint](evidence/checkpoints/6.12.100/standard/01.json)
pins the hashes of all 47 accepted records before restarting collection.
Only the rejected slot and 72 unstarted slots are open. The forecasts,
validator, schedule and decision thresholds remain unchanged.
