# Kernel Lens

An offline Linux 6.12.123 experiment in learning **when an optimization helps**. Nine x86-64 test kernels, their boot logs, the trained regressors and the source explorer are included. The host kernel was left untouched.

**Start with `Kernel-Lens.html`** in a current browser. It opens on the final Opt-in build. Select **Identify binary** and choose `bin/targeted/bzImage` or `bin/targeted/sort.o`. Search for `sort_r_nearly_sorted`, `sort_one_run`, `start_kernel` or `schedule`. Choose **Save source** for the complete mapped file. Choose **Patch** then **Save patch** for the algorithm change. **Run the model** accepts a pattern or 32 to 4,096 unsigned 32-bit keys.

The one-file page contains its own build index, source files, evidence and model. It makes no network requests. If local HTML is disabled in your browser, the Node CLI below uses the same data. These are minimal test guests with no root filesystem. **Do not install them as workstation or server kernels.**

## What changed

The recommended experimental patch is [targeted.patch](patches/targeted.patch). It adds two built-in functions to `lib/sort.c` and declares them in `include/linux/sort.h`.

- `sort_nearly_sorted` has the argument list of `sort`.
- `sort_r_nearly_sorted` has the argument list of `sort_r`.
- No existing caller changes behavior. The new functions are internal to the built-in kernel. They are not new module exports. No model runs in kernel space.

A caller with evidence of ordered, reversed or nearly ordered inputs may use the new entry. Small arrays and custom swaps go directly to heapsort. For eligible arrays the helper guesses direction from two interior records. It checks order and can skip one candidate record at the first inversion. Only after verifying the remaining run does it insert the displaced record and reverse the run if needed. A failed check leaves the input untouched for the original heapsort. The precheck uses constant extra space. It preserves the O(n log n) worst-case bound. As with the original algorithm, callers cannot rely on a stable order for equal keys.

The ordinary Linux implementation occupies the first 770 bytes of this build’s `sort.o` text, identical to the upstream object. The opt-in build has 1,495 text bytes in total. Its additional 725 bytes and the risk of an unproductive scan are reasons to measure before adoption.

## What ran

| Test of the final functions | Result |
|---|---|
| QEMU boot | Upstream `lib_sort`, shared `sort_evidence` and new `sort_hint_evidence` passed |
| Comparison and custom-swap counts | Ordinary entry matches upstream and hinted entry matches Adaptive on all 1,776 cases each |
| Native reference check | 14,674 arrays for each of the original, ordinary and hinted entries matched libc `qsort` |
| Record checks | 135,378 arrays per final entry, including sizes 31, 32 and 33, varying alignments, duplicate keys and 1–24 byte records |
| Independent source check | All mapped source versions have recorded SHA-256 hashes. ELF build IDs and executable bytes agree with the extracted boot payloads |

### Native CPU time

All three runs linked the actual kernel objects into an isolated user-space timing program. Results below compare the opted-in function with the original sort on warm 4,096-key arrays. Each cell is the median of 21 paired CPU-time ratios. Higher is faster.

| Input | Packaged build | Clean rebuild | End-to-end replay |
|---|---:|---:|---:|
| Ordered | 29.23× | 30.91× | 33.35× |
| Reversed | 22.53× | 22.74× | 21.99× |
| Late adjacent inversion | 34.04× | 34.28× | 33.89× |
| One displaced middle key | 16.36× | 16.58× | 16.37× |
| Random | 1.02× | 1.02× | 1.01× |

For random data all three interquartile ranges span 1×. The measurements include copying and sorting identical warm arrays. They do not measure guest CPU time, boot latency or application throughput. See [paired rounds](results/target/timings.csv), [summary](results/target/timings.json), [first rebuild](results/replay/target/timings.json) and [full replay](results/replay/target_final/timings.json).

The [reproduction report](results/replay/comparison.json) checks all nine executable text sections, both guest pathways and 25 model and evidence files. Kernel debug metadata and full artifact digests can change when build paths change.

### How far the evidence travels

The training process used comparator counts as its target. It kept independently specified ordering, record preservation and guard-byte checks outside the ML decision. It used real executions to verify predictions after they were saved. The question tool retrieves evidence using local rules and indexed source text. It does not generate C from machine code.

| Study | Observation |
|---|---|
| Initial screen | Three experimental checks, 616 training examples and 280 examples from five withheld input templates. The first choice was the two-direction check. |
| Adaptive experiment | The learner selected 128 of 1,715 candidates after observing the baseline for all 10,000. It averaged 8.33 percentage points of error on 8,285 held-out arrays. The median of 20 equal-budget random samples was 10.67. |
| Revised model | Added order comparisons two and three keys apart and changed the tree ensemble. On **another** 8,285 arrays, error fell from 10.51 to 0.91 percentage points. Its largest miss was still 31.07 points. |
| Final opt-in rule | On a third 8,285-array set, 2,548 required fewer comparisons, 5,737 tied and none increased. Total calls fell from 201,869,695 to 145,482,942, a 27.93% reduction. |

**The final result relies on a known workload category.** The synthetic generator supplies this label before sorting. The conservative rule sends unknown families to ordinary heapsort. Always opting in saved 29.53% of aggregate calls on the same cohort but increased work on 5,368 individual inputs. There is no guarantee a mixed or changing real workload will share this result.

Two checks limit the performance claim. In six instrumented minimal boots, none of the four nontrivial sorts per boot qualified for the shortcut before KUnit. And for the 578 eligible arrays of file sizes grouped by directory in the Linux source archive, the shortcut increased total comparisons by 0.79%. Ordinary sorting kept the baseline counts. No overall kernel speedup was established.

More detail is in [METHODS.md](METHODS.md). [CHANGES.md](CHANGES.md) identifies each source revision.

## Ask or extract from the command line

Node 20 or later is sufficient. No npm dependencies are needed. From this directory run any of these commands.

~~~sh
node ask.js --binary bin/targeted/bzImage "What changed?"
node ask.js --binary bin/targeted/sort.o "Where is sort_one_run?"
node ask.js --binary bin/targeted/bzImage --extract sort_r_nearly_sorted --out example-sort.c
node ask.js --binary bin/targeted/bzImage --extract start_kernel --out example-main.c
node ask.js "How do you choose?"
node ask.js "What about file sizes?"
node ask.js "Fresh 7302"
node ask.js "Route 8050"
node ask.js --build original "Show source for sort_r"
node ask.js --json "How fast on 4096 ordered keys?"
node ask.js --keys examples/keys.json
node ask.js
~~~

The last command starts a local prompt. Try `How fast on 4096 ordered keys?`, then `What about random?`, then `What about 256?`. Exit with `/quit`. The CLI rejects unknown digests, a conflicting build name, ambiguous source files and overwriting an existing export. The web interface keeps the selected reference build visible after an unmatched file and displays an explicit warning.

The catalog matches these exact nine builds. Recompilation in another directory can change debug paths, build IDs and complete file hashes. The build script produces a new catalog for the rebuilt images. A DWARF line can point into an optimized or inlined body. The original source text and its hash come from the matching tree.

## Repeat the experiment

In the complete download, `linux-6.12.123.tar.xz` is alongside the `kernel-lab/` directory. If using the smaller code bundle, put the separately supplied archive in the parent directory. Its [official location](https://cdn.kernel.org/pub/linux/kernel/v6.x/linux-6.12.123.tar.xz) and SHA-256 are pinned. This study checked the archive against the published checksum list. It did not independently authenticate the signing key.

~~~text
392e4f76ff9c70efabf4dc6d35ed340934b8b8c58e1c02fe8e19c53d842d37d5
~~~

Use x86-64 Linux and a fresh work directory. The test setup used Debian 13, GCC 14.2, binutils 2.44, GNU make, flex, bison, m4, bc, Perl, libelf and OpenSSL development headers, patch, xz, tar, gzip, taskset, Python 3.12 and QEMU 10.0.13 with `qboot.rom`. The native benchmark expects the self-contained sort objects produced by this configuration. Other toolchains may emit different objects or relocations and require new validation.

~~~sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r requirements.txt
python3 -m unittest discover -s tests -v
python3 tests/check_model.py
python3 tools/check_sources.py ../linux-6.12.123.tar.xz
python3 tools/run_case.py examples/keys.json
bash tools/boot.sh bin/targeted/bzImage /tmp/kernel-lens-boot.txt
JOBS=4 bash tools/rebuild.sh ../linux-6.12.123.tar.xz ../new-build
python3 tools/compare.py ../new-build/lab
~~~

The example with 64 keys ran on both kernel entry points. The ML forecast was 86 calls. The measured results were 97 for the opt-in function and 381 for the ordinary one. Run `tools/run_case.py` with your own JSON array to compare the estimate with both compiled functions. Use the native harness only with the trusted lab objects and the matching manifest. The browser and Node CLI only read data.

Set `QEMU_DATA` to the directory containing `qboot.rom` if it differs from `/usr/share/qemu`. The output path of `rebuild.sh` must be new. The script builds in that directory, runs disposable guests with no disk or network, benchmarks the object files, trains and evaluates the models, then indexes the new binaries. Allow several gigabytes of free space. The resulting explorer is at `../new-build/lab/Kernel-Lens.html`. The full linked ELFs are under `../new-build/images/`. No host installation, live patching or external service is used.

The optional browser regression suite uses Python Playwright and a local Chromium executable. Run `CHROMIUM=/usr/bin/chromium python3 tests/browser.py` with Playwright installed. It supplies the local HTML to an offline browser context, exercises three viewport widths and checks downloads without a web server.

## Where to look

- `bin/`, `config/`, `logs/` and `catalog/` contain images, object files, exact build configuration, boot evidence, artifact digests and indexed source.
- `models/` contains readable trees, two fitted forests and the sparse evidence matrices. `results/` contains raw rounds, held-out predictions, training decisions, audit results and the workload rule.
- `src/`, `patches/`, `tools/` and `tests/` contain the changed sources, build inputs, measurement programs, ML pipeline and checks.
- `web/` and `ask.js` implement the offline browser and CLI.

The standalone page, CLI, results and patches can be used without rebuilding. Check the unpacked lab with `sha256sum -c SHA256SUMS` from this directory. See [COPYING](COPYING) and [LICENSES](LICENSES/) for distribution terms. The kernel images and patches are research artifacts.
