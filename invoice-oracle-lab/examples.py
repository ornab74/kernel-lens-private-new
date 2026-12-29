"""Generate held-out invoice observations after the oracle is frozen.

Only the compiled invoice example runs. The learner does not read this file.
The original images here determine scores after the oracle commits its verdicts.
"""
import argparse
import random
import hashlib
from pathlib import Path
import numpy as np
from capture import Capture
from shared import ROOT,INPUT,load,save,digits,amount_from,bag
from policies import PROBE_AMOUNT

WALKTHROUGH="$3,260.55"
KINDS=("incident","revision","move_2","move_3","other_total","moved_incident")
SEED=17813

def reordered(amount):
    seq=list(digits(amount))
    seq[1],seq[2]=seq[2],seq[1]
    return amount_from(seq)

def batches():
    meta=load(INPUT/'archive.json')
    prior=meta['training_amounts']+load(INPUT/'audit_amounts.json')+[WALKTHROUGH,
        PROBE_AMOUNT,"$1,608.15","$1,608.10","$1,024.87","$8,888.88"]
    old={bag(t) for t in prior}
    seen=set()
    rng=random.Random(SEED)
    groups=[]
    for h in range(24):
        values=[]
        while len(values)<24:
            v=rng.randrange(100000,1000000)
            t=f"${v//100:,}.{v%100:02d}"
            if t in seen or t==reordered(t) or bag(t) in old:continue
            values.append(t)
            seen.update([t,reordered(t)])
        if h==23:values.append(WALKTHROUGH)
        groups.append(values)
    return groups

def fingerprint(frozen):
    return {file:hashlib.sha256((frozen/file).read_bytes()).hexdigest()
            for file in ("rule.json","learned.npz")}

def collect(folder,frozen):
    ids=fingerprint(frozen)
    folder.mkdir(parents=True,exist_ok=False)
    plans=batches()
    planes,truth={},{}
    with Capture() as cap:
        for h,totals in enumerate(plans):
            # Recreate all variants using separate invocations of the C renderer.
            for tag,box,offset in [('incident',112,0),('revision',128,0),
                          ('move_2',144,2),('move_3',144,3),('moved_incident',112,2)]:
                planes[f"{h}_{tag}"]=cap.batch(h,totals,box,offset)
            paired=cap.batch(h,totals+[reordered(t) for t in totals])
            truth[str(h)]=paired[:len(totals)]
            planes[f"{h}_other_total"]=paired[len(totals):]
        np.savez_compressed(folder/'cases.npz',**planes)
        np.savez_compressed(folder/'withheld.npz',**truth)
        save(folder/'requests.json',plans)
        save(folder/'identity.json',dict(frozen=ids,seed=SEED,calls=cap.log,
             process_count=cap.processes,render_count=cap.renders))
        print('Evaluation',cap.renders,'renders in',cap.processes,'processes')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('destination',type=Path)
    p.add_argument('--frozen',type=Path,default=ROOT/'frozen')
    a=p.parse_args()
    collect(a.destination,a.frozen)
