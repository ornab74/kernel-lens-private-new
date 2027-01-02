# Model checkpoint

**[Verified GitHub snapshot and storage checks](STORAGE.md)** · **[Restore the original weights](../binary-first/natural/backup)**

The [inventory](index.json) covers **560 files totaling 94,047,247 bytes**
in the main branch. The count includes fitted parameters, model
histories, forecasts and training records. Multiple files can describe
the same model. Check the original references for what each fit actually
predicted, including negative results.

The multi-gigabyte language models have their own [Git LFS storage branch](https://github.com/ornab74/kernel-lens-private-new/tree/model-backup/2027-01-02).
The [restoration guide](../binary-first/natural/backup) gives the
upstream origins, sizes, licenses and download options. The indexed
manifest covers all 124 LFS pieces separately from the main-branch
file count.

## Contents

| Area | Files | What to look for |
|---|---:|---|
| [Kernel system](../kernel-system/models) | 452 | Forecasts, calibration, updates and history by build |
| [Earlier fitted snapshots](snapshots) | 71 | Saved parameters and model records from previous runs |
| [Binary-first work](../binary-first) | 20 | Numeric weights, learned byte responses, training summaries and the external model manifest |
| [Kernel lab](../kernel-lab/models) | 9 | Response matrices, trees and selection decisions |
| [Hyperscale](../hyperscale) | 3 | Cross-series, workload and unseen-build fits |
| [Answer](../invoice-answer-lab), [intent](../invoice-intent-lab) and [oracle](../invoice-oracle-lab) experiments | 5 | Archived answer, intent and oracle parameters and audit |

The new snapshot directory preserves the exact bytes of 70 earlier
kernel model and learning records. It includes four generations of
symbol-to-source location tables, measurement cost models, family and
operator fits and bounded regression forecasts. Repeated copies of the
same checkpoint need only one stored object. The remaining snapshot
exports the weights embedded in the existing
[field demonstration](../docs/generate-invoice-total.html). The numeric
parameters were compared with the published page before archiving.

## Verify

From the repository root run the following on a full checkout. The
second pass reads the blobs directly from Git. A clean work tree alone
cannot establish that all the files have been committed.

```sh
python3 -B model-archive/verify.py --git HEAD
git ls-remote origin refs/heads/main refs/heads/model-backup/2027-01-02
```

`index.json` is a snapshot. The verifier checks every listed length and
SHA-256 digest and allows unrelated new files. It does not load a model,
execute archived programs or fetch weights. For Git LFS verification
use the separate restoration guide.
