# Forecast from the sealed image before boot

This is a separate operational check of the
[cross-series experiment](PLAN.md). It precedes all changed Linux
6.14.11 measurements. It adds no fitting data or scoring rules.

Export a portable `cold.pyz` after freezing the cold forecasts. The
archive contains an image registry, job baselines, event rates and
per-term coefficients. It contains no target measurements. Rebuild
the numerical forecast from those parameters with rational arithmetic
and compare it with the frozen matrix solution. Allow at most
$10^{-8}$ percentage points difference per job and suite because
the exported coefficients are rounded. An unknown binary must be
rejected. The reader does not execute or decompress any image.

Run each of the 52 image and suite combinations in an isolated Python
interpreter with site packages disabled. Verify the normal refusal and
the explicit research answer with all job contributions. Also exercise
the operator stop switch and the unregistered reference image. Publish
the archive, hashes and answer digests before measuring the single
calibration candidate.

After that candidate is measured and the update is frozen, repeat
the process on the 48 combinations of target and suite. Publish
`updated.pyz` and its answer digests **before** the first evaluation
guest. The update can use the calibration observations specified by
the study. Neither archive may depend on evaluation or quality results
from a changed image. Neither may authorize deployment or be used to
waive any measurement. The [6.12 reader](../shadow/README.md) continues
to have its own scope and policies.

## Run an estimate

Restore the [images](../unseen/REPRODUCE.md) and check the SHA-256 of
each archive against its neighboring receipt in a trusted revision.
Run these commands at the repository root with Python 3.12.

```sh
folder=hyperscale/crossseries/evidence
for mode in cold updated; do
    tool="$folder/$mode.pyz"
    python3 -I -S "$tool" --self-test
    python3 -I -S "$tool" --image "$work/images-6.14.11/pair-sfv" \
        --panel exporter --research --jobs
done
```

The forecast is in percentage change of kernel instructions.
The signed contributions are in instructions. The output requires
measurement and is research only. Omit `--research` to exercise the
default refusal. Set `KERNEL_LENS_DISABLE=1` to withdraw the tool even
in research mode. A refusal has exit status 3. An invalid input or
archive has exit status 4.
