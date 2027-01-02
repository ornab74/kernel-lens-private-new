"""Project the complete broad Linux symbol index to name, byte length and source line."""
from argparse import ArgumentParser
import gzip
import json

from language import ROOT, require
from support import h, store

HOME = ROOT/"table"
INDEX = ROOT.parent.parent/"kernel-system/builds/broadbase/index.json.gz"
PATH = HOME/"symbols.tsv.gz"
META = HOME/"data.json"
QUERIES = {
    "broad-count": (2, (("at least", 1024),), "count"),
    "broad-values": (2, (("plus", 63), ("divide", 64)), "values"),
    "broad-annotate": (2, (("at least", 4096), ("times", 8)), "annotate"),
    "broad-sum": (3, (("above", 0), ("below", 1024)), "sum"),
    "size-stats": (2, (("plus", 0),), "stats"),
    "line-stats": (3, (("above", 0),), "stats"),
    "size-histogram": (2, (("plus", 0),), "histogram"),
    "size-buckets": (2, (("divide", 64),), "histogram"),
    "http-status": (1, (("plus", 0),), "histogram"),
    "http-size": (2, (("above", 0),), "stats"),
}


def data():
    raw = gzip.decompress(PATH.read_bytes())
    spec = json.loads(META.read_bytes())
    require(len(raw) == spec["bytes"] and h(raw) == spec["sha256"] and
            raw.count(b"\n") == spec["rows"], "table input")
    return raw


def prepare(create=False):
    raw = INDEX.read_bytes()
    rows = json.loads(gzip.decompress(raw))["symbols"]
    require(len(rows) == 395561 and all(not any(c in x[0] for c in "\t\n\r") and
            0 <= x[3] <= 65535 and 0 <= x[2] < 2**32 for x in rows), "symbol fields")
    table = "".join(f"{x[0]}\t{x[3]}\t{x[2]}\n" for x in rows).encode()
    meta = dict(index=h(raw), sha256=h(table), rows=len(rows), bytes=len(table))
    if create and not PATH.exists():
        with PATH.open("xb") as dest:
            dest.write(gzip.compress(table, mtime=0))
    store(META, meta, create)
    require(data() == table, "different projection")
    print(meta)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create", action="store_true")
    prepare(**vars(cli.parse_args()))
