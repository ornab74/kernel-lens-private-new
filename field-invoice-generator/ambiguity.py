"""A measured ambiguity in the 17 scalar quantities from the earlier fixture."""
from tempfile import TemporaryDirectory
import numpy as np
from generator import save
from layout import Reference, build, invoice_batch, digest


def summarize(images):
    """One aggregate observation per original, archived invoice."""
    ink = images != 0
    rows = images.sum(axis=2, dtype=float)
    weight = rows.sum(axis=1)
    fraction = rows / weight[:, None]
    y = np.arange(40)
    center = fraction @ y
    spread = np.sqrt((fraction*(y-center[:, None])**2).sum(axis=1))
    xmask = ink.any(axis=1)
    right = 200 - np.argmax(xmask[:, ::-1], axis=1)
    hist = fraction.reshape(-1, 10, 4).sum(axis=2)
    data = np.column_stack([right, ink.any(axis=2).sum(axis=1), xmask.sum(axis=1),
                            weight/255., ink.sum(axis=(1, 2)), center, spread, hist])
    assert np.isfinite(data).all() and data.shape[1] == 17
    return data



def compare(typical=False):
    # Same digits in another order, used here only to test representational ambiguity.
    totals = ["$3,260.55", "$3,620.55"] if typical else ["$8,362.01", "$8,632.01"]
    current = Reference()
    profile = current.verify(23)
    with TemporaryDirectory() as tmp:
        images = invoice_batch(build(tmp, 'archive'), profile, totals)
    fields = summarize(images)
    return dict(profile=profile, totals=totals, fields=fields.tolist(),
                equal_coordinates=int((fields[0] == fields[1]).sum()),
                different_pixels=int((images[0] != images[1]).sum()),
                output_sha256=[digest(image.tobytes()) for image in images]), images


if __name__ == '__main__':
    import argparse
    import json
    parser = argparse.ArgumentParser()
    parser.add_argument("--typical", action="store_true")
    report, _ = compare(parser.parse_args().typical)
    print(json.dumps(report, indent=2))
