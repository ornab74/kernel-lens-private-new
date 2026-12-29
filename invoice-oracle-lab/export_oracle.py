"""Compile the exact-appearance policy for one profile into standalone Python."""
from pathlib import Path
import argparse
import base64
import zlib
import numpy as np
from shared import ROOT
from oracle import Frozen
from examples import KINDS,WALKTHROUGH


def pack(plane):
    return base64.b64encode(zlib.compress(plane.tobytes(),9)).decode("ascii")


def generate(frozen=ROOT/'frozen',challenge=ROOT/'challenge'):
    m=Frozen.load(frozen)
    p=m.config["profiles"][23]
    if not p["released"]:
        raise ValueError("No validated layout model")
    shifted={}
    for k in ('fixed','flexible'):
        rules=m.config['policies'][k]['rules']
        if (len(rules)!=1 or rules[0]['comparison']!='full image' or rules[0]['preview_permitted']):
            raise ValueError("The standalone compiler requires a single complete-image rule")
        shifted[k]=rules[0]['max_right_px']
    values={"SCOPE":p["scope"],"SHIFTS":shifted,
            "SLOTS":pack(m.arrays["slot23"]),"LEVELS":pack(m.arrays["table23"])}
    # The demonstration observations are loaded after the model has been compiled.
    with np.load(challenge/'cases.npz',allow_pickle=False) as data:
        values["SAMPLES"]={k:pack(data[f'23_{k}'][-1]) for k in KINDS}
    s=(ROOT/'standalone.txt').read_text(encoding='utf-8')
    for key,entry in values.items():
        s=s.replace('@'+key+'@',repr(entry))
    return s


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination',type=Path)
    parser.add_argument('--frozen',type=Path,default=ROOT/'frozen')
    parser.add_argument('--challenge',type=Path,default=ROOT/'challenge')
    a=parser.parse_args()
    text=generate(a.frozen,a.challenge)
    with a.destination.open('x',encoding='utf-8') as f:
        f.write(text)
