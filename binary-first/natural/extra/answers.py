"""Independent Python contracts for the eight additional tools. Never imported by the writer."""
from collections import Counter, defaultdict
import csv
from io import StringIO
import json
import re


def grayturn(data):
    magic, dims, maximum, raster = data.split(b"\n",3)
    w,h = map(int,dims.split())
    if magic != b"P6" or maximum != b"255" or len(raster) != w*h*3:
        raise ValueError("not the specified PPM")
    gray = bytes((77*r+150*g+29*b+128)//256 for r,g,b in zip(raster[::3],raster[1::3],raster[2::3],strict=True))
    rows = [gray[j:j+w] for j in range(0,len(gray),w)]
    return f"P5\n{h} {w}\n255\n".encode()+b"".join(map(bytes,zip(*reversed(rows),strict=True)))


def routesum(data):
    hits, errors, traffic = Counter(), Counter(), Counter()
    for line in data.splitlines():
        code, n, url = line.split(b"\t")
        key = url.partition(b"?")[0]
        hits[key] += 1
        errors[key] += int(code) >= 400
        traffic[key] += int(n)
    names = sorted(hits, key=lambda name:(-traffic[name],name))
    return b"".join(name+b"\t%d\t%d\t%d\n" % (hits[name],errors[name],traffic[name]) for name in names[:10])


def footprint(data):
    paths, symbols, sizes = defaultdict(set), Counter(), Counter()
    for row in data.splitlines():
        _, size, _, path = row.split(b"\t")
        key, sep, _ = path.partition(b"/")
        if key and sep:
            paths[key].add(path)
            symbols[key] += 1
            sizes[key] += int(size)
    return b"".join(g+b"\t%d\t%d\t%d\n" % (len(paths[g]),symbols[g],sizes[g]) for g in sorted(paths))


def bootgap(data):
    pattern = re.compile(rb"^\[ *([0-9]{1,9})\.([0-9]{6})\]")
    points = [(int(m[1])*1000000+int(m[2]), i) for i,line in enumerate(data.split(b"\n"),1)
              if (m:=pattern.match(line))]
    result = max(((b-a,-i) for (a,_),(b,i) in zip(points,points[1:]) if b>=a), default=None)
    return b"NA\n" if result is None else b"%d\t%d\t%d\n" % (len(points),result[0],-result[1])


def csvjson(data):
    rows = csv.reader(StringIO(data.decode("ascii"), newline=""),strict=True)
    return "".join(json.dumps(r or [""],separators=(",",":"))+"\n" for r in rows).encode()


def transact(data):
    versions = [{}]
    output = []
    for line in data.splitlines():
        op,*parts = line.split(b" ")
        current = versions[-1]
        if op == b"BEGIN":
            versions.append(current.copy())
        elif op == b"COMMIT":
            versions[-2:] = [current]
        elif op == b"ROLLBACK":
            versions.pop()
        elif op == b"SET":
            current[parts[0]] = int(parts[1])
        elif op == b"DEL":
            current.pop(parts[0],None)
        elif op == b"COUNT":
            output.append(str(len(current))+"\n")
        elif op == b"GET":
            output.append(str(current.get(parts[0],"NULL"))+"\n")
        else:
            raise ValueError(op)
    if len(versions) != 1:
        raise ValueError("unclosed transaction")
    return "".join(output).encode()


def linediff(data):
    header, *lines = data.split(b"\n")
    n,m = map(int,header.split())
    a,b = lines[:n],lines[n:n+m]
    # Edit costs on reversed prefixes, with substitutions forbidden.
    dist = [list(range(m+1))]
    for i,x in enumerate(reversed(a),1):
        prev, row = dist[-1], [i]
        for j,y in enumerate(reversed(b),1):
            row.append(prev[j-1] if x == y else min(prev[j],row[-1])+1)
        dist.append(row)
    a.reverse()
    b.reverse()
    changes = []
    while a or b:
        i,j = len(a),len(b)
        if a and b and a[-1] == b[-1]:
            changes.append(b"="+a.pop()+b"\n")
            b.pop()
        elif a and dist[i-1][j]+1 == dist[i][j]:
            changes.append(b"-"+a.pop()+b"\n")
        else:
            changes.append(b"+"+b.pop()+b"\n")
    return b"".join(changes)


def timecode(total):
    s, millis = divmod(total, 1000)
    minutes, seconds = divmod(s,60)
    hours, minutes = divmod(minutes,60)
    return b"%02d:%02d:%02d,%03d" % (hours,minutes,seconds,millis)


def subtitles(data):
    def value(raw):
        h,m,s,ms = map(int, re.split(rb"[:,]",raw))
        return 3600000*h+60000*m+1000*s+ms+int(change)
    change, cues = data.split(b"\n",1)
    result = []
    for cue in cues.split(b"\n\n"):
        if cue:
            _, times, text = cue.split(b"\n",2)
            start, end = map(value, times.split(b" --> "))
            if end > 0:
                result.append(b"%d\n" % (len(result)+1)+timecode(max(0,start))+b" --> "+
                              timecode(end)+b"\n"+text+b"\n\n")
    return b"".join(result)


ORACLES = {fn.__name__:fn for fn in (grayturn,routesum,footprint,bootgap,csvjson,transact,linediff,subtitles)}
