# Hyperscale experiments

## Testing predictions on six Linux releases

Read [the combined results](WORKLOAD_RESULTS.md), [explore the workloads](decisions/README.md)
or [replay the release](unseen/REPRODUCE.md). We tested 147 Linux
images under QEMU TCG. The 902 comparisons include new combinations of
edits, new releases and eight unfamiliar jobs. All five studies missed
at least one criterion. The [offline reader](shadow/README.md) keeps
production use disabled.

| Study | Main question |
|---|---|
| [6.12.123 and .122](unseen/README.md) | How accurately can individual effects predict a new combination? |
| [6.12.100](transport/README.md) | Can updates learned from earlier measurements help on another release? |
| [6.12.124](forward/README.md) | Can the ensemble generalize to all remaining combinations? |
| [6.14.11](crossseries/README.md) | How much does measuring one additional build help? |
| [6.13.12](workloads/README.md) | What happens on a new series with new workloads? |

## Execution fields

The [field calculus guide](FIELD_CALCULUS.md) covers path ranking, exact signed
feedback, reverse sensitivity and measurement selection. From the repository
root, run `python3 -m hyperscale.field_replay --all-splits` to reproduce the
Linux workload experiment from the checked-in counts.

The [Linux field study](linux_field/README.md) builds workload graphs
automatically from registered kernel images, compiler indexes and matching
profile boots. It tests repeat-run predictions on archived comparisons and
fresh QEMU guests. Run `python3 -B -m hyperscale.linux_field.study verify`
from the repository root to replay the primary experiment offline.

## Earlier work

This phase extends the verified fourteen-repair lab. Each component requires its generated report and hashes.

`research/nfc` records an LLCP DM parser audit candidate, local patch, source tests and separate real-object build. It has no assigned CVE. Strict-payload ASAN is distinct from a physical skb allocation overrun. Pre-handler debug/AGF reads and full-stack nonlinear reachability remain outside the proof. Its configuration is separate from the performance baseline.

`mutations` tests 3,072 generated source mutations with unchanged reviewed oracles. Source hashes, observed faults, bounded equivalences, survivors and canonical repair reuse have separate counts. Family/operator transfer failures remain visible. The routing and active-test-refinement siblings preserve the original results and record later evidence separately.

`optimization` screens 4,096 source specializations with literal builds, a sanitized dispatcher and complete byte/count comparison. Exact canonical and literal implementations remain distinct. Counterbalanced timings validate a training winner on reserved mixes. The fixed cost tree predicts extracted-helper CPU cost within this family.

`kernel` reproduces the fourteen-repair image, ELF and configuration exactly. One selected three-file stack receives fresh KUnit and seven fresh paired 35-job comparisons. Generated candidates, helper speed and accepted kernel improvements remain separate counts. QEMU instructions and host helper CPU time have different meanings.

Artifacts: `/workspace/output/kernel-system/hyperscale`. Scratch: `/workspace/scratch/kernel-system/hyperscale`. Earlier accepted artifacts remain immutable.
