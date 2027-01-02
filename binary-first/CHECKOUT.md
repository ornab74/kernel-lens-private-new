# Download only the executable lab

For the free-form prompt experiments and the interactive programs, use
the [small Proof checkout](natural/REPRODUCE.md#small-checkout).
The [model backup](natural/backup) has its own Git LFS branch. Restoring
weights is optional when replaying the archived answers.

For the new Linux applications and kernel filters, use the
[application-only checkout](apps/REPRODUCE.md#small-checkout) or
download its [standalone studio](apps/Studio.html). The commands
below cover the earlier experiments as well.

If you want to try a prompt in your browser, you need just the
[Word Writer HTML file](studio/Word-Writer.html). Choose **Download
raw file** on GitHub and open the saved file locally. The page
contains the learned models and all three Linux writers. It makes
no network requests.

For the code, measurements and tests, use a small checkout. GitHub
supports Git's partial clone filter. It can leave unrelated objects
on the server until requested. Use a current Git client and a fresh
directory for each of the following examples.

## Option 1. Try the demos and recalculate timings

```sh
git clone --single-branch --branch main --no-tags --no-checkout \
  --filter=blob:none --depth=1 \
  https://github.com/ornab74/kernel-lens-private-new.git proof-small
cd proof-small
git sparse-checkout set --no-cone '/LICENSE' '/binary-first/'
git checkout main
sh binary-first/batch/demo.sh
```

The batch demo needs Linux x86-64, a shell, tar and core utilities.
Run any of these from the checkout root to explore the other writers.

```sh
sh binary-first/lab/demo.sh
sh binary-first/words/demo.sh
sh binary-first/lanes/demo.sh
sh binary-first/check/demo.sh
python3 -B binary-first/replay.py
```

The Python replay uses NumPy, GCC for independent checks and executable
temporary storage. It validates the published measurements without
timing your computer. This checkout omits the kernel logs and earlier
Git commits, so leave off `--logs` and `--history`.

## Option 2. Also check publication order and the Linux logs

Keep the commit history on the main branch. Include the archived
experiment data, guest contracts, workload definitions, trial metadata
and baseline identity used by the line-reader experiment. The large
kernel build directories and artifact branch can stay on the server.

```sh
git clone --single-branch --branch main --no-tags --no-checkout \
  --filter=blob:none \
  https://github.com/ornab74/kernel-lens-private-new.git proof-history
cd proof-history
git sparse-checkout set --no-cone \
  '/LICENSE' '/binary-first/' '/hyperscale/' '/restore.py' \
  '/kernel-system/tools/' '/kernel-system/guest/' '/kernel-system/config/' \
  '/kernel-system/builds/base/build.json' '/kernel-system/logs/*/profile/trial.json'
git checkout main
python3 -B binary-first/replay.py --history --logs
```

Keep the quotes. They let Git interpret the patterns. The replay
checks first-parent commit order, verifies source and output hashes,
reruns the line-reader on 208 logs and compares 5,148 contract values.
This checkout is sufficient for the binary lab. To reproduce the
kernel studies themselves, follow the [kernel reproduction guide](../hyperscale/unseen/REPRODUCE.md).

## What we measured

The [latest full replay](verification/README.md) includes the native
batch checker, its eight added unit tests and the seventh timing study.
The measurements below describe the earlier filtered checkouts.

We tried both filtered checkouts from GitHub at commit
`166eb21aeb0b35e5a13182dfb6426a7fb6103d36`. Both passed 59 local
tests and recalculated all six timing studies. All four shell demos
also ran from the small checkout. The history checkout reproduced both
sets of Linux logs. A separate main-branch checkout at
`a16eaaf8bff438ad0b096ccbeb6d018c1d3df807` supplies a size reference.

| Checkout | Space used, including Git data | Compressed Git packs |
|---|---:|---:|
| Executable lab, shallow | 26 MiB | 7.44 MiB |
| Lab, history and selected workload files | 93 MiB | 30.65 MiB |
| Main branch, full worktree | 6.8 GiB | — |

Space is the output of `du -sh .` on this Linux system. Pack sizes
come from `git count-objects -vH`. They measure stored objects, and
do not include transport overhead. A later revision, different
filesystem or Git server can change these numbers. Commands that
request missing blobs can cause additional downloads.
