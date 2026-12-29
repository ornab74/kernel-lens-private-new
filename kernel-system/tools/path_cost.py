#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compare registration CPU time with identical historical labels and the same final revision."""
import argparse
import gc
from pathlib import Path
from statistics import median
import time

from learn import ledger
from pathbook import learn
from surface import ROOT,digest,read,save,tag


def experiment(n,groups=2,root=ROOT):
    entries=ledger(root)
    if not 1<n<=len(entries) or groups<=0 or groups%2:
        raise ValueError("use an existing prefix of at least two kernels and paired orders")
    chain=entries[:n]
    expected=[read(root/"analysis/locations"/(r["build"]+".json")) for r in chain]
    records=[]
    for cycle in range(groups):
        order=["restore","full"]
        if cycle%2:
            order.reverse()
        sample={}
        for method in order:
            gc.collect()
            wall=time.monotonic_ns()
            cpu=time.process_time_ns()
            items=learn(chain,root,quiet=True,incremental=method=="restore")
            used=time.process_time_ns()-cpu
            elapsed=time.monotonic_ns()-wall
            if items!=expected:
                raise ValueError("different location records")
            sample[method]=dict(cpu_ns=used,elapsed_ns=elapsed)
            print(cycle+1,method,"CPU seconds",round(used/1e9,3),"elapsed",round(elapsed/1e9,3),
                  "same final prediction hash",items[-1]["predictions"],flush=True)
            del items
        records.append(dict(order=order,**sample))
    savings=[100*(1-r["restore"]["cpu_ns"]/r["full"]["cpu_ns"]) for r in records]
    return dict(n=n,head=chain[-1]["hash"],build=chain[-1]["build"],scores=tag(expected),
                method=digest(root/"tools/pathbook.py"),groups=records,
                cpu_savings_pct=savings,median_cpu_savings_pct=median(savings),
                scope="Same Python process and verified ledger prefix. Both paths reread the indexes. "
                      "Only the final revision receives a new score on the restore path. "
                      "The comparison excludes compilation, guest execution and initial ledger verification.")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("n",type=int)
    p.add_argument("output",type=Path)
    p.add_argument("--groups",type=int,default=2)
    args=p.parse_args()
    save(args.output,experiment(args.n,args.groups))
