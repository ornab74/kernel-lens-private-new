"""Two controls for normative uncertainty. Neither is used to fit the main oracle."""
import argparse
from pathlib import Path
import numpy as np
from shared import ROOT,INPUT,load,save,csvread,csvwrite
from fields import learn
from policies import PROBE_AMOUNT,learn_policy,answers,verdict

def record_bad_history(dest):
    from capture import Capture
    totals=load(INPUT/'archive.json')['training_amounts']+['$1,608.15','$1,608.10']
    with Capture() as cap:
        # Only the history-prior control deliberately assumes a known bad source.
        a=cap.batch(23,totals,112)
        np.savez_compressed(dest,values=a)

def contradiction(path):
    totals=load(INPUT/'archive.json')['training_amounts']+['$1,608.15','$1,608.10']
    with np.load(path,allow_pickle=False) as f:
        y=f['values']
    estimated=learn(totals,y)
    perceived,why=estimated.infer(PROBE_AMOUNT)
    if perceived is None:
        raise RuntimeError(why)
    with np.load(ROOT/'captured/questions.npz',allow_pickle=False) as f:
        reported=f['cut_total']
        survivors,_=learn_policy(perceived,f,{},required={'cut_total':False})
    consistent=answers(perceived,reported)
    return dict(profile=23,history_count=len(totals),identical_to_rejected=bool(np.array_equal(perceived,reported)),
                agrees_before_review=len(consistent),rejection_label=False,
                rules_after_feedback=len(survivors),verdict=verdict(survivors,consistent))

def scope_check(records):
    """Both worlds give the SAME answers on the reviewed 24 px DejaVu Serif examples.

    A: allow a 0 to 2 px right shift everywhere. B: allow it only for profile 23.
    The model sees the control outputs. Ground-truth scores are read separately.
    """
    audit=[]
    for row in records:
        shared=row['flexible']
        restricted=shared if row['profile']=='23' else row['fixed']
        merged=shared if shared==restricted else "REVIEW"
        why=('field unavailable' if shared=='REVIEW' else
             'policy scope unresolved' if shared!=restricted else 'agreement')
        audit.append(dict(profile=row['profile'],amount=row['amount'],variant=row['variant'],
                            shared=shared,restricted=restricted,status=merged,reason=why))
    return audit

def run(folder,bad,results):
    folder.mkdir(parents=True,exist_ok=False)
    contradiction_record=contradiction(bad)
    pred=[r for r in csvread(results/'predictions.csv') if r['sample']=='challenge']
    controls=scope_check(pred)
    csvwrite(folder/'scope.csv',controls)
    scored=csvread(results/'outcomes.csv')
    assert len(controls)==len(scored)
    false_clears=0
    for a,r in zip(controls,scored):
        assert all(a[k]==r[k] for k in ('profile','amount','variant'))
        truth=r['gold_flexible'] if r['profile']=='23' else r['gold_fixed']
        false_clears+=int(a['shared']=='PASS' and truth=='FAIL')
    counts={k:sum(e['reason']==k for e in controls)
              for k in ('policy scope unresolved','field unavailable','agreement')}
    result=dict(incompatible_source=contradiction_record,scope=counts,
               false_pass_if_restricted_and_shared_assumed=false_clears)
    save(folder/'summary.json',result)
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('destination',type=Path)
    p.add_argument('--bad',type=Path,default=ROOT/'inputs/bad_history.npz')
    p.add_argument('--record',action='store_true')
    p.add_argument('--results',type=Path,default=ROOT/'results')
    args=p.parse_args()
    if args.record:
        if args.bad.exists():
            p.error("Provide an unused path for --bad")
        record_bad_history(args.bad)
    print(run(args.destination,args.bad,args.results))
