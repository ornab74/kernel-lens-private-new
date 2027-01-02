"""Independent answers. Used only in evaluation, never by a writer or a language model."""
from collections import Counter, OrderedDict, defaultdict
import heapq
from itertools import accumulate, groupby
import operator


def rows(records, sep=" "):
    return "".join(sep.join(map(str, row))+"\n" for row in records).encode()


def runs(raw):
    return rows((b, sum(1 for _ in group)) for b, group in groupby(raw))


def symbols(raw):
    n, total = 0, 0
    for row in raw.splitlines():
        size = int(row.split(b"\t")[1])
        if size >= 1024:
            n += 1
            total += size
    return rows([(n, total)], "\t")


def requests(raw):
    data = defaultdict(list)
    for row in raw.splitlines():
        code, amount, _ = row.split(b"\t")
        data[int(code)].append(int(amount))
    return rows(((code, len(data[code]), sum(data[code])) for code in sorted(data)), "\t")


def window(raw):
    k, *values = map(int, raw.split())
    prefix = list(accumulate(values, initial=0))
    best = max((end-begin for end, begin in zip(prefix[k:], prefix)), default="NA")
    return f"{best}\n".encode()


def ranges(raw):
    out = []
    for row in raw.splitlines():
        lo, hi = map(int, row.split())
        if not out or lo > out[-1][1]:
            out.append([lo, hi])
        else:
            out[-1][1] = max(hi, out[-1][1])
    return rows(out)


def queue(raw):
    tokens = iter(map(int, raw.split()))
    workers = [(0, i) for i in range(next(tokens))]
    output = []
    for arrival in tokens:
        clock, worker = heapq.heappop(workers)
        start = max(clock, arrival)
        end = start+next(tokens)
        output.append((worker, start, end))
        heapq.heappush(workers, (end, worker))
    return rows(output)


def pages(raw):
    k, *refs = map(int, raw.split())
    present = OrderedDict()
    hits = 0
    for key in refs:
        if key in present:
            hits += 1
            present.move_to_end(key)
        else:
            present[key] = None
            if len(present) > k:
                present.popitem(last=False)
    return rows([(hits, len(refs)-hits)])


def words(raw):
    counts = Counter(raw.lower().split())
    return b"".join(word+b"\t"+str(n).encode()+b"\n"
                    for word, n in sorted(counts.items(), key=lambda pair: (-pair[1], pair[0])))


def regions(raw):
    values = iter(map(int, raw.split()))
    n, m = next(values), next(values)
    neighbors = [set() for _ in range(n)]
    for _ in range(m):
        x, y = next(values), next(values)
        neighbors[x].add(y)
        neighbors[y].add(x)
    left, sizes = set(range(n)), []
    while left:
        start = left.pop()
        todo, size = [start], 0
        while todo:
            v = todo.pop()
            size += 1
            new = neighbors[v] & left
            left.difference_update(new)
            todo.extend(new)
        sizes.append(size)
    return rows([(len(sizes), max(sizes))])


def routes(raw):
    values = iter(map(int, raw.split()))
    n, m = next(values), next(values)
    edges = [tuple(next(values) for _ in range(3)) for _ in range(m)]
    # Bellman-Ford relaxation using the original edge list, including duplicates.
    d = {0: 0}
    for _ in range(n-1):
        previous = d.copy()
        for x, y, w in edges:
            if x in previous and (y not in d or previous[x]+w < d[y]):
                d[y] = previous[x]+w
        if previous == d:
            break
    return rows((d.get(i, -1),) for i in range(n))


def build(raw):
    values = iter(map(int, raw.split()))
    n, m = next(values), next(values)
    pending = {k: set() for k in range(n)}
    for _ in range(m):
        prerequisite, task = next(values), next(values)
        pending[task].add(prerequisite)
    order = []
    while pending:
        ready = [i for i, deps in pending.items() if not deps]
        if not ready:
            return b"CYCLE\n"
        chosen = min(ready)
        pending.pop(chosen)
        for deps in pending.values():
            deps.discard(chosen)
        order.append((chosen,))
    return rows(order)


def distance(raw):
    x, y = raw.splitlines()
    # A full grid makes the reference independent of the rolling storage scheme.
    d = [[i]+[0]*len(y) for i in range(len(x)+1)]
    d[0] = list(range(len(y)+1))
    for row, a in enumerate(x, 1):
        for col, b in enumerate(y, 1):
            d[row][col] = min(d[row-1][col]+1, d[row][col-1]+1,
                              d[row-1][col-1]+int(a != b))
    return f"{d[-1][-1]}\n".encode()


def life(raw):
    header, *board = raw.splitlines()
    height, width = map(int, header.split())
    live = {(i,j) for i, row in enumerate(board) for j, x in enumerate(row) if x == 35}
    counts = Counter((i+di,j+dj) for i,j in live for di in (-1,0,1) for dj in (-1,0,1) if di or dj)
    cells = {p for p, n in counts.items() if n == 3 or n == 2 and p in live}
    return b"".join(bytes(35 if (r,c) in cells else 46 for c in range(width))+b"\n" for r in range(height))


def blur(raw):
    w, h = raw[:2]
    if len(raw) != 2+w*h:
        raise ValueError("image size")
    # Summed area table, independent of per-pixel neighbor loops.
    integral = [[0]*(w+1) for _ in range(h+1)]
    for y in range(h):
        for x in range(w):
            integral[y+1][x+1] = (raw[2+y*w+x]+integral[y][x+1]+integral[y+1][x]-integral[y][x])
    result = bytearray([w,h])
    for y in range(h):
        for x in range(w):
            x0, x1 = max(0, x-1), min(x+2, w)
            y0, y1 = max(0, y-1), min(y+2, h)
            area = (x1-x0)*(y1-y0)
            mass = integral[y1][x1]-integral[y0][x1]-integral[y1][x0]+integral[y0][x0]
            result.append(mass//area)
    return bytes(result)


def ledger(raw):
    deltas = defaultdict(list)
    for row in raw.splitlines():
        key, delta = row.split(b"\t")
        deltas[key].append(int(delta))
    report = bytearray()
    for key, changes in deltas.items():
        path = list(accumulate(changes, initial=0))
        crossings = sum(b < 0 <= a for a, b in zip(path, path[1:]))
        report.extend(key+f"\t{path[-1]}\t{crossings}\n".encode())
    return bytes(report)


def stack(raw):
    ops = {b"+": operator.add, b"-": operator.sub, b"*": operator.mul}
    items = []
    for word in raw.split():
        if word in ops:
            a, b = items[-2:]
            items[-2:] = [ops[word](a,b)]
        else:
            items.append(int(word))
    result, = items
    return f"{result}\n".encode()


ORACLES = {f.__name__: f for f in (runs, symbols, requests, window, ranges, queue, pages, words,
                                   regions, routes, build, distance, life, blur, ledger, stack)}
