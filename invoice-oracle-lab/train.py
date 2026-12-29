"""Build the frozen invoice oracle from approved examples and simulated labels.

The only opacity observations are the declared training, validation and
question sets. No candidate or evaluation folder is an input to fitting.
"""
from pathlib import Path
import argparse
import numpy as np
from shared import INPUT,ROOT,load,save,csvwrite,summarize
from fields import learn,fill_gaps
from policies import PROBE_AMOUNT,learn_policy,language,answers,verdict,QUESTIONS
from oracle import Frozen

def scope_for(meta,h):
    p=meta['profiles'][h]
    return dict(**p,font=meta['fonts'][p['family']]['sha256'],cairo=meta['cairo'],
                width=200,height=40,format="USD four digits plus cents")

def fit_oracle(folder,captured=ROOT/'captured'):
    folder.mkdir(parents=True,exist_ok=False)
    meta=load(INPUT/'archive.json')
    manifest=load(captured/'manifest.json')
    source=meta['training_amounts']
    calibration=load(INPUT/'audit_amounts.json')
    if set(source)&set(calibration):
        raise ValueError('Shared training and validation amounts')
    maps,profiles,report,status=[],[],[],[]
    arrays={}
    audit={}
    with (np.load(captured/'training.npz',allow_pickle=False) as train,
          np.load(captured/'validation.npz',allow_pickle=False) as checks):
        for h,p in enumerate(meta['profiles']):
            data=train[str(h)]
            labels=manifest['profiles'][h]
            gap=fill_gaps(source)
            first=learn(source,data[:36])
            second=learn(source+[gap],data[:37])
            extra=second.separate(gap)
            if gap!=labels['gap'] or extra!=labels['separate']:
                raise ValueError('Different data collection policy')
            amounts=source+[gap]+([extra] if extra else [])
            model=learn(amounts,data)
            if set(amounts)&set(calibration):
                raise ValueError('Intervention overlaps validation')
            maps.append(model)
            supported=not (model.impossible or model.missing or len(model.ambiguous))
            good=0
            for t,y in zip(calibration,checks[str(h)]):
                prediction,why=model.infer(t)
                equal=bool(prediction is not None and np.array_equal(prediction,y))
                good+=int(equal)
                status.append(dict(profile=h,total=t,observation=why,
                              agreement=int(equal),different_pixels="" if prediction is None
                              else int((prediction!=y).sum())))
            release=bool(supported and good==len(calibration))
            why="validated" if release else ("incompatible pixel model" if model.impossible
                   else "unresolved training ambiguity" if not supported else "validation mismatch")
            if release:
                # At every location all retained functions agree for every legal input.
                axes=np.argmax(model.valid,axis=0).astype(np.uint8)
                table=np.take_along_axis(model.values,axes[None,None,:],axis=0)[0]
                arrays[f"slot{h}"]=axes
                arrays[f"table{h}"]=table
            profiles.append(dict(profile=h,scope=scope_for(meta,h),released=release,reason=why))
            report.append(dict(profile=h,**p,observations=len(data),new_1=gap,new_2=extra or "",
                      ambiguous_after_1=len(second.ambiguous),unexplained=model.impossible,
                      ambiguous_final=len(model.ambiguous),constants=int(model.constant.sum()),
                      validated=good,validation_size=len(calibration),decision=why))
            if h==23:
                # Log possible explanations, never give the learner a future test amount.
                audit["missing_before"]=first.missing
                audit["queries"]=[gap,extra]
                audit["cells"]=[dict(x=int(k%200),y=int(k//200),
                                before=second.explain(k),after=model.explain(k))
                                for k in second.ambiguous]
    model=maps[23]
    field,reason=model.infer(PROBE_AMOUNT)
    if field is None or not profiles[23]["released"]:
        raise ValueError('The intent example is outside the fitted scope')
    label_source=load(INPUT/'review.json')
    hypotheses=language()
    policies={"unreviewed":{"rules":[r.as_dict() for r in hypotheses],"trace":[]}}
    with np.load(captured/'questions.npz',allow_pickle=False) as questions:
        for name in ('fixed','flexible'):
            # The simulated incident brief identifies a clipped total as wrong.
            rules,trace=learn_policy(field,questions,label_source[name],
                                     required={'cut_total':label_source[name]['cut_total']})
            policies[name]=dict(rules=[r.as_dict() for r in rules],trace=trace)
        audit["illustrations"]=[dict(question=k,
                 accepted_by=sum(r in answers(field,questions[k]) for r in hypotheses),
                 unchecked=verdict(hypotheses,answers(field,questions[k]))) for k in QUESTIONS]
    spec=dict(assumptions="Synthetic decisions. Each 144 px historical image is treated as accepted. One policy is shared across supported profiles.",
              profiles=profiles,policies=policies)
    frozen=Frozen(spec,arrays)
    for h in range(24):
        if profiles[h]['released']:
            for j,t in enumerate(calibration):
                y,why=frozen.expected(h,t,profiles[h]["scope"])
                if y is None or not np.array_equal(y,maps[h].infer(t)[0]):
                    raise AssertionError('Wrong compiled map')
    np.savez_compressed(folder/'learned.npz',**arrays)
    save(folder/'rule.json',spec)
    save(folder/'ambiguity.json',audit)
    csvwrite(folder/'profiles.csv',report)
    csvwrite(folder/'validation.csv',status)
    print('Supported profiles',sum(p['released'] for p in profiles),'of',len(profiles))
    print('Policies',[(k,len(v['rules'])) for k,v in policies.items()])
    return frozen

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('destination',type=Path)
    p.add_argument('--capture',type=Path,default=ROOT/'captured')
    a=p.parse_args()
    fit_oracle(a.destination,a.capture)
