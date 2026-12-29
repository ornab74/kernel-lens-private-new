"""Check the follow-up on earlier deferred cases and fresh paired-digit designs.

The saved reference images are observed after predictions. The fresh design
covers the ordered pairs of digits in all five adjacent positions. This is
not exhaustive across all six slots. The first study remains frozen.
"""
from pathlib import Path
import argparse
import random
import numpy as np
from shared import ROOT,INPUT,DOMAINS,amount_from,digits,load,save,csvwrite
from examples import fingerprint,PROBE_AMOUNT,WALKTHROUGH
from oracle import Frozen
from fields import fill_gaps

MORE=(1,13)


def pair_design(forbidden):
    # Two free indices. Consecutive linear forms have determinant 1 or -1
    # modulo 10. Map the first coordinate to 1..9 and relabel each column.
    rng=random.Random(8191)
    for _ in range(128):
        keys=[rng.sample(list(map(int,d)),len(d)) for d in DOMAINS]
        proposals=[amount_from([keys[j][r] for j,r in enumerate(
            (a%9,b,a,(a+b)%10,(a+2*b)%10,(a+3*b)%10))])
             for a in range(10) for b in range(10)]
        if len(set(proposals))!=100 or set(proposals)&set(forbidden):
            continue
        x=[digits(t) for t in proposals]
        for j in range(5):
            if len({(u[j],u[j+1]) for u in x})!=len(DOMAINS[j])*len(DOMAINS[j+1]):
                raise AssertionError('Pair design failed')
        return proposals
    raise ValueError('Could not reserve the additional audit design')


def run(output,extended,old,saved=None):
    output.mkdir(parents=True,exist_ok=False)
    model=Frozen.load(extended)
    old_samples=load(old/'requests.json')
    meta=load(INPUT/'archive.json')
    prior=meta['training_amounts']+load(INPUT/'audit_amounts.json')
    prior += [a for sample in old_samples for a in sample]
    prior += [PROBE_AMOUNT,WALKTHROUGH,fill_gaps(meta['training_amounts']),'$1,608.10'] + meta['previous_exact_checks']
    new=pair_design(prior)
    fields={}
    for h in MORE:
        for k,items in (('deferred',old_samples[h]),('fresh',new)):
            fields[(h,k)]=np.stack([model.expected(h,a,model.config['profiles'][h]['scope'])[0]
                                   for a in items])
    save(output/'frozen_before_audit.json',dict(oracle=fingerprint(extended),totals=new))
    np.savez_compressed(output/'predicted.npz',**{f'{h}_{k}':v for (h,k),v in fields.items()})
    if saved is None:
        from capture import Capture
        with Capture() as cap:
            probes={str(h):cap.batch(h,new) for h in MORE}
    else:
        with np.load(saved,allow_pickle=False) as reference:
            probes={str(h):reference[str(h)] for h in MORE}
    np.savez_compressed(output/'observed.npz',**probes)
    records=[]
    with np.load(old/'withheld.npz',allow_pickle=False) as truth:
        for h in MORE:
            for k,items,observed in (('deferred',old_samples[h],truth[str(h)]),('fresh',new,probes[str(h)])):
                for t,x,y in zip(items,fields[(h,k)],observed):
                    records.append(dict(profile=h,cohort=k,amount=t,disagreements=int((x!=y).sum())))
    csvwrite(output/'check.csv',records)
    counts={}
    for tag in ('deferred','fresh'):
        sample=[r for r in records if r['cohort']==tag]
        counts[tag]=dict(n=len(sample),exact=sum(r['disagreements']==0 for r in sample),
            max_pixel_difference=max(r['disagreements'] for r in sample))
    save(output/'summary.json',counts)
    return counts


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('destination',type=Path)
    p.add_argument('--extended',type=Path,default=ROOT/'extended')
    p.add_argument('--old',type=Path,default=ROOT/'challenge')
    p.add_argument('--saved',type=Path)
    a=p.parse_args()
    print(run(a.destination,a.extended,a.old,a.saved))
