"""Reassign blocks of whole font families to stress-test transfer.

This is a descriptive sensitivity analysis on the same 24 original families.
One old observation per branch. Thirty-two new queues per test block.
"""
from pathlib import Path
import argparse
import json
import numpy as np
from threadpoolctl import threadpool_limits

from learn import catalogue, fit, prob_stats, KINDS
from queue_lab import make, automatic, replay
from study import save_json, save_csv

HERE=Path(__file__).resolve().parent


def run(src,dest,runs=32):
    dest.mkdir(parents=True,exist_ok=False)
    data = np.load(src/"original.npy",allow_pickle=False)
    outcomes = np.load(src/"compared.npy",allow_pickle=False)
    meta = json.loads((src/"meta.json").read_text())
    blocks = np.arange(len(data)).reshape(4,24)
    rows, summary = [],{}
    for group in range(4):
        indices = np.roll(blocks,-group,axis=0)
        fit_ids,cal_ids,test_ids = indices[:2].ravel(),indices[2],indices[3]
        assert len(np.unique(indices))==96
        model=fit(data[fit_ids],data[cal_ids])
        test=data[test_ids]
        profiles = [meta["profiles"][i]["family"] for i in test_ids[::4]]
        ref=catalogue(test)
        for i in range(runs):
            seed = 32600+group*1000+i
            q = make(seed,outcomes[test_ids])
            missing = q.confirmed<0
            field=q.history(test,1)
            for k,prob in model.scores(field,ref,1).items():
                stats = replay(q,prob)[0]
                audit = automatic(q,prob)
                p = prob_stats(prob[missing],q.registry[missing])
                rows.append(dict(group=group,seed=seed,policy=k,**stats,**audit,**p))
        current={"held_out":profiles}
        for k in KINDS:
            sub=[r for r in rows if r["group"]==group and r["policy"]==k]
            current[k]={key:float(np.mean([r[key] for r in sub])) for key in
                    ("top1","supported","baseline","eligible","proposed","unsupported","nll")}
        summary[group]=current
        print("Block",group,profiles,{k:round(current[k]["supported"]) for k in KINDS},flush=True)
    save_csv(dest/"sensitivity.csv",rows)
    save_json(dest/"sensitivity.json",summary)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dest",type=Path)
    parser.add_argument("--source",type=Path,default=HERE/"reference/observations")
    parser.add_argument("--runs",type=int,default=32)
    args=parser.parse_args()
    with threadpool_limits(limits=1):
        run(args.source,args.dest,args.runs)
