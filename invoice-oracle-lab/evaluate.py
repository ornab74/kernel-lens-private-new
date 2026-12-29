"""Predict first. Save decisions. Then open the reference set for scoring."""
import argparse
from pathlib import Path
import hashlib
import numpy as np
from collections import Counter
from shared import INPUT,ROOT,load,save,csvwrite,csvread,summarize
from examples import KINDS, WALKTHROUGH, fingerprint
from oracle import Frozen
from policies import answers,language,Rule,verdict

def digest(field):
    return hashlib.sha256(field.tobytes()).hexdigest()

def predict(frozen, challenge, dest):
    model=Frozen.load(frozen)
    totals=load(challenge/'requests.json')
    meta=load(INPUT/'archive.json')
    full=language()
    fixed=[Rule(**q) for q in model.config['policies']['fixed']['rules']]
    flex=[Rule(**q) for q in model.config['policies']['flexible']['rules']]
    rows=[]
    with np.load(challenge/'cases.npz',allow_pickle=False) as trials:
        for h,batch in enumerate(totals):
            observed={name:trials[f'{h}_{name}'] for name in KINDS}
            for i,t in enumerate(batch):
                field,why=model.expected(h,t,model.config['profiles'][h]['scope'])
                before=observed['incident'][i]
                for k in KINDS:
                    candidate=observed[k][i]
                    pos=answers(field,candidate) if field is not None else None
                    rows.append(dict(sample="walkthrough" if t==WALKTHROUGH else "challenge",
                        profile=h,**meta["profiles"][h],index=i,amount=t,variant=k,
                        field=why,fixed=verdict(fixed,pos),flexible=verdict(flex,pos),
                        unreviewed=verdict(full,pos),copy_incident="PASS" if np.array_equal(before,candidate) else "FAIL",
                        estimate=digest(field) if field is not None else "",observed=digest(candidate)))
    csvwrite(dest,rows)
    return rows

def accepted(reference,candidate,limit):
    # This scoring rule uses the held-out 144 px rendition, never the learned field.
    for k in range(limit+1):
        if not np.any(candidate[:,:k]) and np.array_equal(candidate[:,k:],reference[:,:200-k]):
            return "PASS"
    return "FAIL"

def perf(rows,policy,ground):
    matched=Counter((r[policy],r[ground]) for r in rows)
    tp=matched['PASS','PASS']
    tn=matched['FAIL','FAIL']
    fp=matched['PASS','FAIL']
    fn=matched['FAIL','PASS']
    other=sum(c for (p,_),c in matched.items() if p=='REVIEW')
    return dict(total=len(rows),correct_pass=tp,correct_fail=tn,
                false_pass=fp,false_fail=fn,review=other,
                decided=tp+tn+fp+fn)

def classify(a,b):
    if 'REVIEW' in (a,b):
        return 'review'
    if a=='FAIL':
        return 'corrected' if b=='PASS' else 'still fails'
    return 'preserved' if b=='PASS' else 'regressed'

def score(predictions,challenge,output):
    # The reference is opened only after the prediction file is closed.
    rows=csvread(predictions)
    targets={}
    with (np.load(challenge/'withheld.npz',allow_pickle=False) as gold,
          np.load(challenge/'cases.npz',allow_pickle=False) as trials):
        reference={i:gold[str(i)] for i in range(24)}
        outputs={k:trials[k] for k in trials.files}
        for row in rows:
            h,i,k=int(row['profile']),int(row['index']),row['variant']
            want,actual=reference[h][i],outputs[f'{h}_{k}'][i]
            assert digest(actual)==row['observed']
            features=summarize(np.stack([want,actual]))
            summary_ok=np.allclose(features[0],features[1],rtol=0,atol=1e-9)
            row.update(gold_fixed=accepted(want,actual,0),gold_flexible=accepted(want,actual,2),
                     same_summary="PASS" if summary_ok else "FAIL",reference=digest(want),
                     changed_pixels=int(np.count_nonzero(actual!=want)))
            if k=='incident':
                targets[h,i]=row
        for row in rows:
            before=targets[int(row['profile']),int(row['index'])]
            row['before_fixed']=before['fixed']
            row['relation_fixed']=classify(before['fixed'],row['fixed'])
            row['relation_flexible']=classify(before['flexible'],row['flexible'])
            row['obligation']='repair' if before['gold_fixed']=='FAIL' else 'preserve'
    case=[r for r in rows if r['sample']=='walkthrough']
    batch=[r for r in rows if r['sample']=='challenge']
    csvwrite(output/'walkthrough.csv',case)
    csvwrite(output/'outcomes.csv',batch)
    summary={}
    for tag in ('all',)+KINDS:
        records=batch if tag=='all' else [r for r in batch if r['variant']==tag]
        summary[tag]={m:perf(records,m,'gold_flexible' if m=='flexible' else 'gold_fixed')
                      for m in ('fixed','flexible','unreviewed','copy_incident','same_summary')}
    check=[r for r in batch if r['variant']=='revision']
    amt=[r for r in check if r['estimate']]
    summary["invoice_predictions"]=dict(requested=len(check),predicted=len(amt),
                   plane_exact=sum(r['estimate']==r['reference'] for r in amt),review=len(check)-len(amt))
    summary["by_obligation"]={k:dict(Counter(r['relation_fixed'] for r in batch if r['variant']==k))
                         for k in KINDS}
    summary["repair_subset"]={}
    for k in KINDS:
        subset=[r for r in batch if r["variant"]==k and r['obligation']=='repair']
        summary['repair_subset'][k]=dict(size=len(subset),
                different_from_incident=sum(r['copy_incident']=='FAIL' for r in subset),
                actually_correct=sum(r['gold_fixed']=='PASS' for r in subset),
                model_corrected=sum(r['relation_fixed']=='corrected' for r in subset),
                model_review=sum(r['relation_fixed']=='review' for r in subset))
    summary["intents_disagree"]=sum(r['gold_fixed']!=r['gold_flexible'] for r in batch)
    summary["unreviewed_disagreement_decided"]=sum(r['gold_fixed']!=r['gold_flexible'] and
                                            r['unreviewed']!='REVIEW' for r in batch)
    save(output/'summary.json',summary)
    return summary

def main(destination,frozen,challenge):
    if fingerprint(frozen)!=load(challenge/'identity.json')['frozen']:
        raise RuntimeError('Evaluation dataset belongs to a different frozen rule')
    destination.mkdir(parents=True,exist_ok=False)
    predict(frozen,challenge,destination/'predictions.csv')
    result=score(destination/'predictions.csv',challenge,destination)
    for k in ['invoice_predictions','all','repair_subset','by_obligation','intents_disagree','unreviewed_disagreement_decided']:
        print(k,result[k])

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination',type=Path)
    parser.add_argument('--frozen',type=Path,default=ROOT/'frozen')
    parser.add_argument('--challenge',type=Path,default=ROOT/'challenge')
    a=parser.parse_args()
    main(a.destination,a.frozen,a.challenge)
