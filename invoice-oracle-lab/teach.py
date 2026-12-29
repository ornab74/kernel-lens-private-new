"""Apply a set of illustrative invoice judgments. Find the next useful question.

Example use: python3 teach.py --reject cut_total digits_swapped --accept right_2
The learned appearance field is never refit to a draft. This command does not
modify the archived data, the original labels, or the frozen rule.
"""
import argparse
from pathlib import Path
import numpy as np
from shared import ROOT,INPUT,load,save
from oracle import Frozen
from policies import PROBE_AMOUNT,QUESTIONS,answers,verdict,refine,language,next_question


def elicit(accepted=(),rejected=(),frozen=ROOT/'frozen',captured=ROOT/'captured'):
    keys=set(accepted)|set(rejected)
    if not keys<=set(QUESTIONS):
        raise ValueError('Unknown example')
    questions=load(INPUT/'review.json')['questions']
    model=Frozen.load(frozen)
    scope=model.config['profiles'][23]['scope']
    field,_=model.expected(23,PROBE_AMOUNT,scope)
    if field is None:
        raise ValueError("The example is outside scope")
    with np.load(captured/'questions.npz',allow_pickle=False) as data:
        cases={q:answers(field,data[q]) for q in QUESTIONS}
    surviving=language()
    for label,names in ((True,accepted),(False,rejected)):
        for q in names:
            surviving=refine(surviving,cases[q],label)
    ask=next_question(surviving,{k:v for k,v in cases.items() if k not in keys})
    return dict(example_profile=scope, example_amount=PROBE_AMOUNT,
            accepted=list(accepted),rejected=list(rejected),
            surviving=[r.as_dict() for r in surviving],next_id=ask,next_text=questions.get(ask),
            judgments={k:verdict(surviving,cases[k]) for k in cases})


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--accept',nargs='+',choices=QUESTIONS,default=[])
    p.add_argument('--reject',nargs='+',choices=QUESTIONS,default=[])
    p.add_argument('--save',type=Path)
    args=p.parse_args()
    info=elicit(args.accept,args.reject)
    print(len(info['surviving']),'consistent rules')
    for name,status in info['judgments'].items():
        print(name.ljust(20),status)
    if info['next_id']:
        print('Next question',info['next_id'])
        print(info['next_text'])
    elif not info['surviving']:
        print('REVIEW. Inconsistent labels or incomplete choice of rules.')
    elif len(info['surviving'])==1:
        print('Remaining rule',info['surviving'][0])
    if args.save:
        if args.save.exists():p.error("Use a new filename for the snapshot")
        save(args.save,info)
