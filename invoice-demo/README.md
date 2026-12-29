# The missing digit

This small offline experiment illustrates how a repair team could share a test result with other teams waiting on the same fact. It uses an invoice layout change and four fictional branches. It contains no production data, security patch or machine learning model.

## Inspect the recorded run

See the four PNGs and `results.json` in `reference/`. The PNGs contain black text on a transparent background. Use a light background when viewing them.

Both programs print **$1,024.87** in 24 px type. The only build setting we vary is the width of the column, from 144 to 112 pixels. The original shows all digits in each font. Compare each candidate with the original in the **same** font. The comparator checks the 200 by 40 pixel alpha planes byte for byte. In this fixture the amount should look identical.

| Font | Original | Revised | Alpha pixels changed |
| --- | --- | --- | ---: |
| Open Sans | $1,024.87 | $1,024.87 | 0 |
| DejaVu Sans Mono | $1,024.87 | $1,024.8 | 91 |

The wider font lost the final 7. The reference run lost ink in columns 113 through 124, counting from zero. Every other pixel was unchanged. Pixel equality is a narrow check. It cannot establish that either build is generally correct or that a security issue is fixed.

## Repeat the measurement

Use a Linux machine with Python 3.9 or newer, a C11 compiler (`cc`), a linker with GNU-style library naming, the Cairo runtime (`libcairo.so.2`), Fontconfig (`fc-match`), Open Sans and DejaVu Sans Mono. The program uses the system Cairo headers when available. All Python imports are from the standard library. No network access is needed to run it.

From the directory containing this readme, choose a fresh output directory and run

```sh
python3 run.py my-run
```

You will get four images and `my-run/results.json`. The driver builds the two local executables once, runs each under the required conditions, then removes its temporary build directory. It refuses to overwrite an existing output directory. It also stops if Fontconfig reports a substitute family.

The JSON records the compiler, Cairo version, font files selected by Fontconfig and file hashes for reproducibility. Different system font settings or library versions may change the pixel counts. Inspect your own outputs before interpreting the numbers. The hashes describe the local run and do not attest to trusted provenance.

## Read the replay

North and South use Open Sans. West uses DejaVu Sans Mono. East has no current font record, so its next action is always to confirm the font. Apart from the font, the two installed builds, runtime, input and test are fixed for all branches. Each paired comparison runs both builds.

The driver tries three methods with empty caches. The first is the baseline. The second shares a result only for an exact match in this fixed experiment. The last is a deliberately incomplete comparison that always takes the first known branch’s result for all other known branches.

| Method | Paired checks per order | Orders disagreeing with the baseline |
| --- | ---: | ---: |
| Check each known branch | 3 | Reference |
| Match the builds and font | 2 | 0 of 24 |
| Ignore the font | 1 | 24 of 24 |

The `replay` section shows the named order North, South, West, East. The `order_test` section covers all 24 permutations of those four entries. Its counters record **orders** containing at least one disagreement of each kind. There are 16 orders where a standard font is seen first and West would incorrectly proceed. In the other 8, West is seen first and North and South would incorrectly pause.

These permutations exercise one constructed example. They provide no estimate of how often a real repair will fail or how much clock time a real team could save. No decision here authorizes release. A real service needs its own current identity, policy, independent repair evidence and verification after rollout.

## Files

- `invoice.c` renders the amount using Cairo.
- `run.py` builds the two variants, compares the outputs and replays the queue.
- `reference/` contains the recorded images and machine-readable results.
