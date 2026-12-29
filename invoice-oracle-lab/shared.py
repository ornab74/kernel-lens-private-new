"""Data and strict currency format for the invoice oracle experiment."""
from pathlib import Path
import csv
import json
import re
import numpy as np

ROOT = Path(__file__).resolve().parent
INPUT = ROOT / "inputs"
TEMPLATE = re.compile(r"\$[1-9],[0-9]{3}\.[0-9]{2}")
DOMAINS = (np.arange(1, 10),) + (np.arange(10),) * 5


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save(path, obj):
    Path(path).write_text(json.dumps(obj, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def digits(amount):
    if not isinstance(amount, str) or TEMPLATE.fullmatch(amount) is None:
        raise ValueError("Expected one invoice total of the form $d,ddd.dd")
    return tuple(int(ch) for ch in amount if ch.isdigit())


def amount_from(seq):
    if len(seq) != 6 or any(not isinstance(d, (int, np.integer)) or
                            isinstance(d, bool) or d not in DOMAINS[i] for i, d in enumerate(seq)):
        raise ValueError("Expected six valid digits")
    s = "".join(map(str, seq))
    return f"${s[0]},{s[1:4]}.{s[4:]}"


def bag(amount):
    return "".join(map(str, sorted(digits(amount))))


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




def csvwrite(path,rows):
    with Path(path).open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

def csvread(path):
    with Path(path).open(newline='') as f:
        return list(csv.DictReader(f))
