"""Learn to rank follow-up inventory checks for the fixed invoice fixture.

Only the first build's old, ordinary invoice observations are visible. Rows
are font/size profiles. Columns of a returned score matrix are the reference
catalogue. They confer no permission to reuse a test result.
"""
from dataclasses import dataclass
import json
from pathlib import Path
import numpy as np
from scipy.optimize import minimize_scalar
from scipy.special import log_softmax, softmax
from sklearn.covariance import LedoitWolf
from sklearn.ensemble import HistGradientBoostingClassifier
from threadpoolctl import threadpool_limits

REF = 12
KINDS = ("counts", "distance", "metric", "trees")


def fields(path):
    """Load original fields only. The second build has a different file."""
    x = np.load(Path(path)/"original.npy", allow_pickle=False)
    profiles = json.loads((Path(path)/"meta.json").read_text())["profiles"]
    assert x.shape == (96,48,17) and np.isfinite(x).all()
    result = {}
    for key in ("fit","cal","test"):
        result[key] = x[[r['split'] == key for r in profiles]]
    return result


def samples(x, n, count, rng):
    """Sample n distinct archival observations per branch and return the mean."""
    p = np.repeat(np.arange(len(x)),count)
    col = rng.random((len(p),x.shape[1]-REF)).argsort(axis=1)[:,:n]
    return x[p[:,None],col+REF].mean(axis=1),p


def catalogue(x):
    return x[:, :REF].mean(axis=1)


def difference(branch, reference):
    return branch[:, None, :] - reference[None, :, :]


def temperature(logits, truth):
    # Average negative log likelihood across whole normalization groups.
    ix = np.arange(len(truth)), truth
    def metric(t):
        return -float(np.mean(log_softmax(logits/np.exp(t),axis=1)[ix]))
    r = minimize_scalar(metric, bounds=(-6.,6.), method='bounded')
    if not r.success:
        raise RuntimeError("Calibration failed")
    return float(np.exp(r.x))


@dataclass
class Ranker:
    std: np.ndarray
    within: np.ndarray
    trees: HistGradientBoostingClassifier
    scales: dict

    def metric_only(self, branch, reference, n):
        gap = difference(branch, reference)/self.std
        raw = -np.einsum("ijk,kl,ijl->ij",gap,self.within,gap,optimize=True)
        return softmax(raw / self.scales[n]["metric"],axis=1)

    def logits(self, branch, reference):
        gap = difference(branch, reference)
        x = gap / self.std
        distance = -np.linalg.norm(x,axis=2)
        metric = -np.einsum("ijk,kl,ijl->ij",x,self.within,x,optimize=True)
        strength = self.trees.decision_function(np.abs(x.reshape(-1,x.shape[-1])))
        return {"distance":distance,"metric":metric,"trees":strength.reshape(distance.shape)}

    def scores(self, branch, reference, n):
        vals = self.logits(branch, reference)
        prior = np.full((len(branch),len(reference)),1/len(reference))
        return {"counts":prior, **{k:softmax(v/self.scales[n][k],axis=1) for k,v in vals.items()}}


def fit(train, cal):
    """The family split is fixed before fitting. No target labels in features."""
    std = train.reshape(-1,train.shape[-1]).std(axis=0)
    std[std<1e-9] = 1.
    center = train.mean(axis=1,keepdims=True)
    noise = ((train-center)/std).reshape(-1,len(std))
    within = LedoitWolf(assume_centered=True).fit(noise).precision_
    train_blocks, train_y = [],[]
    for n in (1,4):
        branch, p = samples(train,n,48,np.random.default_rng(111+n))
        diff = np.abs(difference(branch,catalogue(train))/std)
        train_blocks.append(diff.reshape(-1,len(std)))
        train_y.append((p[:,None]==np.arange(len(train))).ravel())
    tree = HistGradientBoostingClassifier(max_iter=75,max_leaf_nodes=15,
                 learning_rate=.1,l2_regularization=2,random_state=123,early_stopping=False)
    tree.fit(np.concatenate(train_blocks),np.concatenate(train_y))
    model = Ranker(std,within,tree,{})
    for n in (1,4):
        branch,p = samples(cal,n,100,np.random.default_rng(701+n))
        logits = model.logits(branch,catalogue(cal))
        model.scales[n] = {k:temperature(v,p) for k,v in logits.items()}
    return model


def prob_stats(probs, truth):
    idx = np.arange(len(truth))
    true_prob = probs[idx,truth]
    best = probs.argmax(axis=1)
    confidence = probs[idx,best]
    correct = best == truth
    at95 = confidence>=.95
    group = np.minimum((confidence*10).astype(int),9)
    ece = sum(abs(float((correct-confidence)[group==b].sum())) for b in range(10))/len(idx)
    return {"top1":float(np.mean(correct)),
            "top3":float(np.mean(np.any(np.argsort(-probs,axis=1)[:,:3]==truth[:,None],axis=1))),
            "nll":float(-np.log(np.maximum(true_prob,1e-15)).mean()),
            "brier":float((np.square(probs).sum(axis=1)-2*true_prob+1).mean()),
            "top1_calibration_gap":ece,
            "share_over_95":float(np.mean(at95)),
            "error_over_95":float((~correct & at95).sum()/max(1,at95.sum()))}


if __name__=="__main__":
    with threadpool_limits(limits=1):
        d=fields("reference/observations")
        model=fit(d["fit"],d["cal"])
        print("Temperature scaling",model.scales)
        for n in (1,4):
            x,y=samples(d['test'],n,100,np.random.default_rng(554+n))
            for k,p in model.scores(x,catalogue(d['test']),n).items():
                print(n,k,{key:round(value,4) for key,value in prob_stats(p,y).items()})
