"""Visible examples, withheld input generators and registered timing workloads."""
import gzip

from random import Random

from shared import ROOT, check, sha
from .references import ORACLES, rows
from .tasks import TASKS

SEED = 501981
SAMPLES = {
    "runs": (b"aaaBBaa", b"\x00\x00\n\xff"),
    "symbols": (b"func\t23\t10\nlow\t1024\t10\nhigh\t1234\t44\n", b""),
    "requests": (b"404\t12\t/lost\n200\t0\t/home\n404\t8\t/books\n", b""),
    "window": (b"3\n-5 10 -2 7 -20\n", b"3 12 -4\n"),
    "ranges": (b"2 5\n4 9\n9 10\n20 21\n", b""),
    "queue": (b"2\n0 4\n0 2\n1 3\n8 1\n", b"1\n2 6\n3 1\n"),
    "pages": (b"2 1 2 1 3 1 2\n", b"1 0 0 0 1\n"),
    "words": (b"Pen ink PEN nib Ink pen\n", b"Z y! z Y!\tX\n"),
    "regions": (b"6 3\n0 1\n4 5\n2 1\n", b"3 0\n"),
    "routes": (b"4 3\n0 1 6\n0 2 2\n2 1 1\n", b"3 2\n1 0 2\n0 2 0\n"),
    "build": (b"4 3\n1 0\n1 2\n3 2\n", b"3 2\n1 2\n2 1\n"),
    "distance": (b"kitten\nsitting\n", b"\nabc\n"),
    "life": (b"3 3\n...\n###\n...\n", b"2 2\n##\n##\n"),
    "blur": (bytes([2,2,10,20,30,40]), bytes([3,1,99,0,0])),
    "ledger": (b"milk\t-2\negg\t+4\nmilk\t-3\nmilk\t6\nmilk\t-2\n", b"red apple\t0\nred apple\t-2\n"),
    "stack": (b"2 3 + 4 *\n", b"7 -4 -\n"),
}


def visible(name):
    return [(x, (0, ORACLES[name](x))) for x in SAMPLES[name]]


def sequence(numbers, sep=" "):
    return (sep.join(map(str, numbers))+"\n").encode()


def graph(n, edges):
    return rows([(n, len(edges)), *edges])


def edge_inputs(name):
    return {
        "runs": (b"", b"\0", b"a\n\n\nb", bytes(range(256))*2, b"\xff"*6000),
        "symbols": (b"x\t1023\t-", b"a\t0\ts\nb\t1024\tt\n", b"c\t4294967295\t0\nc\t1\t5\n"),
        "requests": (b"100\t0\tx\n599\t0\ty", b"307\t98\th\n", b"599\t1\tz\n100\t9999999\tx\n599\t2\tz\n"),
        "window": (b"1", b"4 -3 -4 -1 -2 -100", b"1 -8 -6 -1 -2", b"2 -2 4 -2 4 -2", b"2 0 0"),
        "ranges": (b"-12 0\n-4 -1\n0 1", b"-1 1", b"1 2\n1 10\n1 3\n11 20\n"),
        "queue": (b"4\n", b"2 0 100 1 2 2 3 10 20", b"3 0 1 0 1 0 1 50 9 50 1 50 1 50 1"),
        "pages": (b"64", b"3 3 1 9 3 5 3 9 1", b"2 99999 0 99999 0 1 0 99999"),
        "words": (b"", b"\n \t\r\n", b"cat\tCat cat. cat? \n", b"z Z b B a C C", b"9 11 10 9 A+ a+"),
        "regions": (b"1 0", b"4 3 2 2 2 2 0 0", b"5 5 1 2 2 3 3 4 4 1 4 0"),
        "routes": (b"1 1 0 0 1", b"2 0", b"3 5 0 1 0 0 1 4 1 0 1 1 2 2 0 2 6",
                   b"4 5 0 1 40 0 1 5 0 2 10 2 3 3 1 2 2"),
        "build": (b"1 1 0 0", b"1 0", b"5 2 2 3 3 2", b"5 2 2 0 2 1", b"9 0"),
        "distance": (b"\n\n", b"abc\nabc\n", b"a \n a\n", b"ab\nba\n", b"letters\n\n"),
        "life": (b"1 1\n#\n", b"2 3\n#.#\n###\n", b"1 4\n###.\n", b"3 3\n###\n###\n###\n"),
        "blur": (bytes([1,1,255]), bytes([1,4,0,64,128,255]), bytes([3,3])+bytes(range(9))),
        "ledger": (b"", b"x\t-4\nx\t4\nx\t-1\nx\t1", b"z\t0\nA\t-8\nz\t-2\nA\t2\nA\t-4"),
        "stack": (b"-111", b"0 0 * 0 +", b"2 3 7 * -", b"90 8 3 - 4 - *"),
    }[name]


def random_case(name, rng, large=False):
    r = rng.randrange
    n = r(1, 24)
    if name == "runs":
        return b"".join(bytes([r(256)])*r(1,32) for _ in range(n))
    if name == "symbols":
        return rows(((f"name{i}", r(2049), i) for i in range(n)), "\t")
    if name == "requests":
        return rows(((r(100,600), r(20001), f"/p{r(20)}") for _ in range(n)), "\t")
    if name == "window":
        return sequence([r(1,n+4)]+[r(-5000,5001) for _ in range(n)], "\t")
    if name == "ranges":
        n = 45000 if large else n
        starts = sorted(r(-4*n, 4*n) for _ in range(n))
        return rows((x, x+r(1,18)) for x in starts)
    if name == "queue":
        count = 35000 if large else n*2
        starts = sorted(r(count*6) for _ in range(count))
        return sequence([13 if large else r(1,6)])+rows((a, r(1,120)) for a in starts)
    if name == "pages":
        cap = r(1,8)
        return sequence([cap]+[r(cap+4) for _ in range(n*4)])
    if name == "words":
        return sequence([rng.choice(("ab","B", "1", "b", "Q", "Z", "abc.", "ab!", "AB", "aB"))
                         for _ in range(n*3)])
    if name == "regions":
        n = 100 if large else n
        return graph(n, [(r(n), r(n)) for _ in range(32000 if large else r(3*n))])
    if name == "routes":
        n = 32 if large else n
        return graph(n, [(r(n), r(n), r(1000)) for _ in range(24000 if large else r(4*n))])
    if name == "build":
        n = 100 if large else n
        order = rng.sample(range(n), n)
        pairs = [(a,b) for i,a in enumerate(order) for b in order[i+1:] if r(3) == 0]
        if not large and r(3) == 1:
            pairs = sorted(set(pairs+[(r(n), r(n)) for _ in range(n)]))
        rng.shuffle(pairs)
        return graph(n, pairs)
    if name == "distance":
        return b"".join(bytes(rng.choices(b" aBbcD.", k=256 if large else r(1,28)))+b"\n" for _ in range(2))
    if name == "life":
        h,w = (80,80) if large else (r(2,10),r(1,12))
        return sequence([h,w])+b"".join(bytes(rng.choices(b"...##", k=w))+b"\n" for _ in range(h))
    if name == "blur":
        w,h = (100,100) if large else (r(1,10),r(1,10))
        return bytes([w,h])+rng.randbytes(w*h)
    if name == "ledger":
        items = ["blue ball", "sofa", "2", "LAMPS", "9.9", "bottle", "x"]
        if large:
            items = [f"shelf {i}" for i in range(1000)]
        return rows(((rng.choice(items),r(-100,101)) for _ in range(42000 if large else n*3)), "\t")
    if name == "stack":
        # Limit multiplication so every valid intermediate fits in int64.
        if large:
            return sequence([7]+[x for i in range(65000) for x in (r(-30,31), rng.choice(("+","-")))])
        tokens = [r(-15,16)]
        for _ in range(n):
            tokens += [r(-20,21), r(-3,4), "*", rng.choice(("+", "-"))]
        return sequence(tokens)
    raise KeyError(name)


def real(rel):
    return gzip.decompress((ROOT.parent/"apps"/rel).read_bytes())


def workload(name):
    if name == "runs":
        return real("inputs/png.gz")
    if name == "symbols":
        return real("table/symbols.tsv.gz")
    if name == "requests":
        return real("inputs/requests.tsv.gz")
    if name == "window":
        return b"127\n"+real("inputs/sort.gz")
    if name == "pages":
        data = real("inputs/symbols.tsv.gz")
        return sequence([32]+[int(s.split(b"\t")[1]) % 100000 for s in data.splitlines()])
    if name == "words":
        # Take the frequency trace of the first 500 distinct folded log terms.
        tokens = real("wide/inputs/find.gz").split()
        keep = set(list(dict.fromkeys(t.lower() for t in tokens))[:500])
        return b"\n".join(t for t in tokens if t.lower() in keep)
    return random_case(name, Random(SEED*17+list(TASKS).index(name)), True)


def cases(name):
    for i, pair in enumerate(visible(name)):
        yield "visible-"+str(i), *pair
    rng = Random(SEED+list(TASKS).index(name))
    for i, data in enumerate(edge_inputs(name)):
        yield "edge-"+str(i), data, (0, ORACLES[name](data))
    seen = set(SAMPLES[name]) | set(edge_inputs(name))
    for i in range(24):
        data = random_case(name, rng)
        while data in seen:
            data = random_case(name, rng)
        seen.add(data)
        yield "random-"+str(i), data, (0, ORACLES[name](data))
    raw = workload(name)
    yield "workload", raw, (0, ORACLES[name](raw))


def index():
    check(set(ORACLES) == set(SAMPLES) == set(TASKS), "coverage")
    return {k: {label: dict(input=sha(data), size=len(data), expected=sha(out), length=len(out),
                           status=status) for label, data, (status, out) in cases(k)} for k in TASKS}
