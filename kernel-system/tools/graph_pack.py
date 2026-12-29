#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Package sorted dependency edges as gaps and runs while preserving every reader."""
from surface import tag


def encode(row):
    if not row:
        raise ValueError("empty consumer row")
    last=-1
    packed=[]
    for i in row:
        if type(i) is not int or i<=last:
            raise ValueError("non-increasing consumer IDs")
        gap=i-last-1
        if gap:
            packed.append(gap)
        elif packed and packed[-1]<=0:
            packed[-1]=min(packed[-1],-1)-1
        else:
            packed.append(0)
        last=i
    return packed


def decode(row,limit):
    result=[]
    last=-1
    for token in row:
        if type(token) is not int or token==-1:
            raise ValueError("invalid consumer token")
        if token<0:
            if last-token>=limit:
                raise ValueError("run exceeds graph")
            result.extend(range(last+1,last-token+1))
            last-=token
        else:
            last+=token+1
            if last>=limit:
                raise ValueError("reference exceeds graph")
            result.append(last)
    if not result:
        raise ValueError("empty consumer list")
    return result


def portable(graph):
    readers=[]
    for row in graph["readers"]:
        tokens=encode(row)
        if decode(tokens,len(graph["objects"]))!=row:
            raise ValueError("reader list did not round trip")
        readers.append(tokens)
    return {**graph,"readers":readers,"readerFormat":"gap-run-1"}


def restore(packed):
    record=dict(packed)
    if record.pop("readerFormat")!="gap-run-1":
        raise ValueError("unknown reader format")
    record["readers"]=[decode(row,len(record["objects"])) for row in record["readers"]]
    return record


if __name__=="__main__":
    import argparse
    import gzip
    from surface import ROOT,read,load_gz,canon
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("build")
    args=p.parse_args()
    key=read(ROOT/"dependencies"/(args.build+".json"))["graph"]
    here=ROOT/"dependencies"/(key+".json.gz")
    graph=load_gz(here)
    compressed=portable(graph)
    recovered=restore(compressed)
    if graph!=recovered or tag(recovered)!=key:
        raise ValueError(key)
    print("Verified",key,"consumer sets",len(graph["readers"]),
          "edges",sum(map(len,graph["readers"])),flush=True)
    for name,doc in (("Original",graph),("Gaps and runs",compressed)):
        raw=canon(doc)
        print(name,len(raw),"text bytes",len(gzip.compress(raw,compresslevel=6,mtime=0)),
              "gzip bytes",flush=True)
