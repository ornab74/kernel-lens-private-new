"""Fixed query panel, held out from the single-operation trainer."""
import gzip
import json
from random import Random
import re

from chain import MAX, OPERATIONS, OUTPUTS, POSITIVE, prompt
from datasets import get
from language import ROOT, require
from support import h, store


SEED = 30321109
LENGTHS = (2, 3, 4, 8, 16, 32, 64, 128)
FAMILIES = ("arithmetic", "threshold", "mixed", "empty")
COUNT = 4096
REAL = {
    "symbols": (2, (("at least", 128), ("plus", 63), ("divide", 64)), "annotate"),
    "requests": (1, (("at least", 400), ("below", 500)), "count"),
}


def make_tables(create):
    index = ROOT.parent.parent/"kernel-system/builds/base/index.json.gz"
    raw = index.read_bytes()
    require(h(raw) == json.loads((ROOT/"inputs/manifest.json").read_bytes())["sort"]["source"]["index"],
            "symbol source differs")
    records = json.loads(gzip.decompress(raw))["symbols"]
    require(all(x[3] >= 0 and not any(b in x[0]+x[1] for b in "\t\r\n") for x in records), "column")
    symbols = "".join(f"{r[0]}\t{r[3]}\t{r[2]}\t{r[1]}\n" for r in records).encode()
    log = get("http")
    requests = bytearray()
    for line in log.splitlines():
        path, status, size = re.fullmatch(rb'.*?"GET (\S+) HTTP/1\.1" ([0-9]{3}) (\d+) .*', line).groups()
        requests += b"\t".join([status, size, path])+b"\n"
    tables = {"symbols": (symbols, raw), "requests": (bytes(requests), log)}
    info = {}
    for key, (table, src) in tables.items():
        path = ROOT/"inputs"/(key+".tsv.gz")
        if create and not path.exists():
            with path.open("xb") as f:
                f.write(gzip.compress(table, mtime=0))
        require(gzip.decompress(path.read_bytes()) == table, "TSV differs")
        info[key] = dict(bytes=len(table), sha256=h(table), source=h(src), lines=table.count(b"\n"))
    store(ROOT/"inputs/tables.json", info, create)
    print(info)


def table(key):
    data = gzip.decompress((ROOT/"inputs"/(key+".tsv.gz")).read_bytes())
    require(json.loads((ROOT/"inputs/tables.json").read_bytes())[key]["sha256"] == h(data), "table")
    return data


def inputs(col, seed):
    rng = Random(seed)
    values = [0, 1, 2, 3, 7, 8, 9, 10, 31, 32, 63, 64, 127, 128, 255, 256, 1023, 1024,
              65535, 65536, 2**31-1, 2**31, MAX-1, MAX]+[rng.getrandbits(32) for _ in range(40)]
    lines = []
    for i, value in enumerate(values):
        cols = [b"key-"+str(i).encode(), b"", b"\x80\xff", b"example", b"extra\x00data"]
        cols[col-1] = str(value).rjust(12 if i % 6 == 0 else 1, "0").encode()
        lines.append(b"\t".join(cols))
    return b"".join(line+(b"" if i == len(lines)-1 else b"\r\n" if i % 3 == 1 else b"\n")
                    for i, line in enumerate(lines))


def panel():
    rng = Random(SEED)
    held = json.loads((ROOT/"chain_training.json").read_bytes())["labels"]
    seen_args = {x["argument"] for x in held}
    seen_columns = {x["column"] for x in held}
    seen = set()
    while len(seen) < COUNT:
        i = len(seen)
        n = LENGTHS[i % 8]
        col = rng.randint(1, 4)
        require(col not in seen_columns, "overlap with training column")
        output = OUTPUTS[(i//8) % 4]
        mode = FAMILIES[(i//32) % 4]
        steps = []
        for j in range(n):
            if mode == "threshold" and j == 0:
                token, value = "at least", rng.choice((1, 33, 127, 16384, 2**31, MAX))
            elif mode == "empty" and j == n-1:
                token, value = "below", 0
            else:
                token = rng.choice(OPERATIONS if mode == "mixed" else OPERATIONS[:10])
                value = rng.choice([0, 1, 2, 3, 127, 255, 256, 65535, 2**31, MAX]
                                   if rng.randrange(5) == 0 else [rng.getrandbits(32)])
                if value == 0 and token in POSITIVE:
                    value = 3
            require(value not in seen_args, "overlap with training operand")
            steps.append((token, value))
        spec = col, tuple(steps), output
        key = prompt(*spec)
        if key not in seen:
            seen.add(key)
            yield i, mode, spec, inputs(col, SEED+i)


def invalid():
    valid = b"column 1 | plus 1 | values"
    yield from (b"", b"foo", b"a"*4095, b"a"*4096, b"a"*65536, valid*2, valid+b"\n"+valid,
                valid+b"\0", valid+b"\r", b"column 1 | count", valid.replace(b" | ", b"|"),
                valid.replace(b" | ", b"   "), valid.replace(b"values", b""),
                valid.replace(b"plus", b"column"), valid.replace(b"plus", b"scale"),
                b"column 2 | "+129*b"plus 4 | "+b"sum")
    for part in [b"column 1", *(w.encode()+b" 1" for w in OPERATIONS)]:
        w = part[:-1]
        bad = [b"00", b"01", b"-1", b"+1", b"\0", b" 1", b"1 ", b"1.0",
               b"4294967296", b"18446744073709551616", b"999999999999999999", b"", b"\xff"]
        if w.decode().strip() in POSITIVE:
            bad.append(b"0")
        if w == b"column ":
            bad.extend([b"65536", b"100000"])
        for n in bad:
            if w == b"column ":
                yield valid.replace(b"column 1", w+n)
            else:
                yield valid.replace(b"plus 1", w+n)


if __name__ == "__main__":
    import sys
    make_tables("--create" in sys.argv)
