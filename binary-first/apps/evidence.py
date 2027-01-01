"""Content-addressable, compact observations with no in-place replacements."""
import gzip
import json
from language import require
from support import h


def encoded(doc):
    return (json.dumps(doc, sort_keys=True, separators=(",", ":"), allow_nan=False)+"\n").encode()


def load(path):
    raw = gzip.decompress(path.read_bytes())
    doc = json.loads(raw)
    require(encoded(doc) == raw, "noncanonical observation "+str(path))
    return doc


def keep(path, doc, create=False):
    data = encoded(doc)
    if create and not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as f:
            f.write(gzip.compress(data, compresslevel=9, mtime=0))
    require(gzip.decompress(path.read_bytes()) == data, "different evidence "+str(path))
    return h(data)
