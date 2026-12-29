"""Recreate the archived observations, then collect informative ordinary totals."""
from pathlib import Path
import argparse
import numpy as np
from capture import Capture
from shared import INPUT, load, save, summarize
from fields import learn,fill_gaps
from policies import PROBE_AMOUNT,QUESTIONS

def capture_training(folder):
    folder.mkdir(parents=True,exist_ok=False)
    past=load(INPUT/'archive.json')['training_amounts']
    val=load(INPUT/'audit_amounts.json')
    prior=np.load(INPUT/'fit.npy',allow_pickle=False)
    held=np.load(INPUT/'requests.npy',allow_pickle=False)
    raw,validation,info={},{},[]
    gap=fill_gaps(past)
    with Capture() as c:
        for h in range(24):
            fields=c.batch(h,past+[gap])
            assert np.allclose(summarize(fields[:-1]),prior[h],rtol=0,atol=1e-10)
            model=learn(past+[gap],fields)
            extra=model.separate(gap)
            if extra:
                fields=np.concatenate([fields,c.batch(h,[extra])])
            raw[str(h)]=fields
            info.append(dict(profile=h,total_count=len(fields),gap=gap,separate=extra))
        training_count=c.renders
        for h in range(24):
            planes=c.batch(h,val)
            assert np.allclose(summarize(planes),held[h],rtol=0,atol=1e-10)
            validation[str(h)]=planes
        afterval=c.renders
        questions={'cut_total':c.batch(23,[PROBE_AMOUNT],112)[0],
                   'digits_swapped':c.batch(23,['$8,632.01'])[0]}
        for px in range(1,5):
            questions[f'right_{px}']=c.batch(23,[PROBE_AMOUNT],144,px)[0]
        assert tuple(questions)==QUESTIONS
        np.savez_compressed(folder/'training.npz',**raw)
        np.savez_compressed(folder/'validation.npz',**validation)
        np.savez_compressed(folder/'questions.npz',**questions)
        save(folder/'manifest.json',dict(profiles=info,training=training_count,
             validation=afterval-training_count,question_renders=c.renders-afterval,
             total=c.renders,processes=c.processes,calls=c.log))
        print('Training',training_count,'validation',afterval-training_count,
              'questions',c.renders-afterval,'processes',c.processes)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('destination',type=Path)
    capture_training(p.parse_args().destination)
