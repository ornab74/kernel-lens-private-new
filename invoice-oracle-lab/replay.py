"""Rebuild the study from recorded fields, optionally recapturing the C output."""
from pathlib import Path
import argparse
import filecmp
import numpy as np
from shared import ROOT
from train import fit_oracle
from evaluate import main as evaluate
from limits import run as limits
from pair_rules import upgrade
from followup import run as followup
from export_oracle import generate

def same_dir(source,reproduced):
    assert {f.name for f in source.iterdir()}=={f.name for f in reproduced.iterdir()}
    for p in source.iterdir():
        clone=reproduced/p.name
        if p.suffix=='.npz':
            with np.load(p,allow_pickle=False) as old,np.load(clone,allow_pickle=False) as other:
                assert old.files==other.files
                for key in old.files:
                    np.testing.assert_array_equal(old[key],other[key])
        elif not filecmp.cmp(p,clone,shallow=False):
            raise RuntimeError('Changed output '+str(clone))

def reproduce(dest,recapture=False):
    dest.mkdir(parents=True,exist_ok=False)
    captured=ROOT/'captured'
    challenge=ROOT/'challenge'
    bad=ROOT/'inputs/bad_history.npz'
    recheck=ROOT/'more/observed.npz'
    if recapture:
        from collect import capture_training
        from examples import collect
        from limits import record_bad_history
        captured=dest/'captured'
        challenge=dest/'challenge'
        bad=dest/'bad_history.npz'
        recheck=None
        capture_training(captured)
        same_dir(ROOT/'captured',captured)
    frozen=dest/'frozen'
    fit_oracle(frozen,captured)
    same_dir(ROOT/'frozen',frozen)
    if recapture:
        collect(challenge,frozen)
        same_dir(ROOT/'challenge',challenge)
        record_bad_history(bad)
    evaluate(dest/'results',frozen,challenge)
    limits(dest/'controls',bad,dest/'results')
    upgrade(dest/'extended',frozen,captured)
    followup(dest/'more',dest/'extended',challenge,recheck)
    emitted=generate(frozen,challenge)
    (dest/'learned_invoice_oracle.py').write_text(emitted,encoding='utf-8')
    assert emitted==(ROOT/'learned_invoice_oracle.py').read_text(encoding='utf-8')
    for name in ('results','controls','extended','more'):
        same_dir(ROOT/name,dest/name)
    print('Reproduced all results and the standalone invoice oracle.')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('destination',type=Path)
    p.add_argument('--recapture',action='store_true')
    a=p.parse_args()
    reproduce(a.destination,a.recapture)
