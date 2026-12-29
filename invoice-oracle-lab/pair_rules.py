"""Follow-up model for opacity supported by two neighboring digits.

The original fit and evaluation are not changed. This module reuses only
their declared training and calibration fields to fit two more profiles.
For each unresolved pixel, retain a pair only if the fitted effects are
identified, integer, in range and exact on training. Abstain on ambiguity.
"""
import argparse
from pathlib import Path
import numpy as np
from shared import INPUT,ROOT,DOMAINS,load,save
from fields import learn,design
from oracle import Frozen


def vectorize(x,j):
    return np.column_stack([np.ones(len(x))]+[(x[:,k]==d)
              for k in (j,j+1) for d in DOMAINS[k][1:]])


def effect_pairs(totals,images,unknowns):
    x=design(totals)
    y=images.reshape(len(totals),-1)[:,unknowns].astype(float)
    solutions={int(i):[] for i in unknowns}
    for j in range(5):
        features=vectorize(x,j)
        theta,_,rank,_=np.linalg.lstsq(features,y,rcond=None)
        if rank!=features.shape[1]:
            continue
        combos=np.array([[a,b] for a in range(10) for b in range(10)])
        pair_x=np.zeros((len(combos),6),int)
        pair_x[:,j:j+2]=combos
        predictions=vectorize(pair_x,j)@theta
        for u,index in enumerate(unknowns):
            if np.max(np.abs((features@theta)[:,u]-y[:,u]))>1e-7:
                continue
            matrix=predictions[:,u].reshape(10,10)
            if np.max(np.abs(matrix-np.rint(matrix)))>1e-7:
                continue
            rounded=np.rint(matrix).astype(int)
            if rounded.min()<0 or rounded.max()>255:
                continue
            solutions[int(index)].append(dict(index=int(index),left=j,rank=int(rank),table=rounded.tolist()))
    if any(len(value)!=1 for value in solutions.values()):
        return None
    return [value[0] for value in solutions.values()]


def upgrade(folder,base=ROOT/'frozen',captured=ROOT/'captured'):
    folder.mkdir(parents=True,exist_ok=False)
    orc=Frozen.load(base)
    meta=load(INPUT/'archive.json')
    labels=load(captured/'manifest.json')
    validation=load(INPUT/'audit_amounts.json')
    changed=[]
    with np.load(captured/'training.npz',allow_pickle=False) as train, np.load(captured/'validation.npz',allow_pickle=False) as checks:
        for h,profile in enumerate(orc.config['profiles']):
            if profile["released"]: continue
            item=labels['profiles'][h]
            totals=meta["training_amounts"]+[item['gap']]+([item['separate']] if item['separate'] else [])
            images=train[str(h)]
            basic=learn(totals,images)
            if basic.missing or len(basic.ambiguous) or not basic.impossible: continue
            indices=np.flatnonzero(~basic.valid.any(axis=0))
            rules=effect_pairs(totals,images,indices)
            if rules is None:continue
            axes=np.argmax(basic.valid,axis=0).astype(np.uint8)
            table=np.take_along_axis(basic.values,axes[None,None,:],axis=0)[0]
            orc.arrays[f"slot{h}"]=axes
            orc.arrays[f"table{h}"]=table
            profile.update(pairs=rules,released=True,reason='validated with adjacent digits')
            train_ok=sum(np.array_equal(orc.expected(h,a,profile["scope"])[0],y)
                         for a,y in zip(totals,images))
            val_ok=sum(np.array_equal(orc.expected(h,a,profile["scope"])[0],y)
                       for a,y in zip(validation,checks[str(h)]))
            if (train_ok,val_ok)!=(len(totals),len(validation)):
                profile.update(released=False,reason='validation mismatch in follow-up')
            changed.append(dict(profile=h,additional_training=0,interactions=len(rules),
                           train_equal=train_ok,validation_equal=val_ok,approved_model=profile['released']))
    np.savez_compressed(folder/'learned.npz',**orc.arrays)
    save(folder/'rule.json',orc.config)
    save(folder/'changes.json',changed)
    print(changed)
    return changed


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('destination',type=Path)
    p.add_argument('--frozen',type=Path,default=ROOT/'frozen')
    p.add_argument('--capture',type=Path,default=ROOT/'captured')
    a=p.parse_args()
    upgrade(a.destination,a.frozen,a.capture)
