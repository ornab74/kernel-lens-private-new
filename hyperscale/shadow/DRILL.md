# Offline reader acceptance exercise

This is an operational check separate from the three prospective scores.
We chose the exercises before opening any candidate outcomes. No result
from this exercise enters model fitting, uncertainty widths or eligibility.

After the final archive is published, restore the following candidates
and their clean references from the public artifact branch. Each
candidate already has coverage on all four suites.

| Linux | Edit combination |
|---|---|
| 6.12.123 | `stock-sf` |
| 6.12.122 | `digits-bv` |
| 6.12.100 | `pair-sfv` |
| 6.12.124 | `mib-sbv` |

First call the standalone reader with site packages disabled. Record its
default answer and its explicit research response for all 16 requests
before any new measurement. Check each response against the packaged
model. Reject an unknown image, an unmeasured suite or a disabled reader.
Check withdrawal, reactivation and measured reader overhead separately.

Run one new clean reference and one new candidate guest for each request,
giving **32 additional measurements**. Use no shared controls. Keep all
valid records and any failed attempts. Verify the identities, checks and
raw counters. Reject any match to the previous evaluation, calibration or
stock inputs. Feed the measured pair through the documented offline
monitor and compare with an independent computation of the change.

Report the 16 decisions, measured errors, alerts and overlaps. A research
estimate from a study that missed a target must produce an alert even if
the fresh error is tiny. The exercise succeeds operationally when the
recording, withdrawal and escalation paths behave as specified. Passing
it cannot override a failed accuracy gate. The repetitions use the same
machine and emulator. A production canary and a recovery drill involving
a live service would require a separate environment and owner.

## Run the exercise

The offline command below rechecks the saved responses and observations.
It requires the trusted archive, source code and evidence on `main`.
It needs no QEMU installation.

```sh
python3 -B -m hyperscale.shadow.drill verify
```

To collect a new repetition, follow [the build guide](../unseen/REPRODUCE.md).
Use separate directories beneath `$work` for the four restored image
sets, named `images-6.12.123` and so on. The commands below create clean
links to these directories, with regular files for each image. Publish
the registration before collecting the fresh pairs.

```sh
mkdir "$work/subjects"
for v in 6.12.123 6.12.122 6.12.100 6.12.124; do
    ln -s "$work/images-$v" "$work/subjects/$v"
done
paper="$work/fresh-exercise"
python3 -B -m hyperscale.shadow.drill freeze --images "$work/subjects" --dest "$paper"
```

```sh
python3 -B -m hyperscale.shadow.drill collect --images "$work/subjects" --dest "$paper" \
    --standard "$work/standard" --applications "$work/applications" \
    --exporter "$work/exporter" --postgres "$work/postgres" --workers 4
python3 -B -m hyperscale.shadow.drill score --images "$work/subjects" --dest "$paper"
python3 -B -m hyperscale.shadow.drill verify --dest "$paper"
```
