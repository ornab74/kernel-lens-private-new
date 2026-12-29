"""Time the in-memory invoice calculation on the recorded fixture."""
import argparse
import json
import platform
from pathlib import Path
from time import perf_counter_ns
from threadpoolctl import threadpool_limits
import numpy as np
from learn import fit, fields, catalogue
from links import counts_by_receipt, choose
from queue_lab import make, FIRST_SEED, BUDGET, comparison

BASE = Path(__file__).resolve().parent/'reference'/'observations'


def run(src, repeat):
    data = fields(src)
    model = fit(data["fit"],data["cal"])
    ref = catalogue(data["test"])
    measured = np.load(src/"compared.npy",allow_pickle=False)[-24:]
    q = make(FIRST_SEED,measured)
    x = q.history(data["test"],1)
    truth = model.scores(x,ref,1)["metric"]
    table = []
    for k in range(repeat+5):
        tick = 1
        rec = q.receipts[:tick]
        start = perf_counter_ns()
        prob = model.metric_only(x,ref,1)
        t1 = perf_counter_ns()
        counts = counts_by_receipt(q.branch,q.needs,q.local,len(q.confirmed),rec,tick)
        selected,_ = choose(prob,q.confirmed,counts,rec,BUDGET)
        t2 = perf_counter_ns()
        # Simulation lookup time excluded from both compute stages.
        verified = q.confirmed.copy()
        verified[selected] = q.registry[selected]
        t3 = perf_counter_ns()
        edges = comparison(q,verified,tick)[0]
        t4 = perf_counter_ns()
        np.testing.assert_allclose(prob,truth)
        if k>=5:
            table.append([(t1-start)/1e6,(t2-t1)/1e6,(t4-t3)/1e6,
                          ((t2-start)+(t4-t3))/1e6])
    return dict(machine=platform.machine(),repeats=repeat,warmup=5,threads=1,
                supported=int((edges>=0).sum()), columns=["score","choose","update","total"],
                median_ms=np.median(table,axis=0).tolist(), samples_ms=table)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out",type=Path)
    parser.add_argument("--source",type=Path,default=BASE)
    parser.add_argument("--repeat",type=int,default=101)
    args=parser.parse_args()
    with threadpool_limits(limits=1):
        result=run(args.source,args.repeat)
    with args.out.open("x") as f:
        json.dump(result,f,indent=2)
    print("Median milliseconds",result["median_ms"])
