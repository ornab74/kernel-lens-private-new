"""Connect the learned invoice profile scores to one-step request planning.

This optional derivation is separate from the eight-record arrival replay.
Every check is an alternative complete answer for each row in its known mask.
The caller supplies one distribution per branch. Profile uncertainty is
shared. Conditional on the profile, job completions are independent.
"""
from __future__ import annotations
import numpy as np


def gains(branch, weights, profile_scores, covers, job_profile, yield_prob, pending=()):
    """Conditional expected additional coverage of each unused proposed test.

    covers[i,j] checks required amounts and known scope rules. It excludes
    the uncertain profile match. A positive score is a planning estimate only.
    """
    branch = np.asarray(branch)
    u = np.asarray(weights,float)
    q = np.asarray(profile_scores,float)
    m = np.asarray(covers)
    h = np.asarray(job_profile)
    p = np.asarray(yield_prob,float)
    if (q.ndim!=2 or branch.ndim!=1 or branch.shape!=u.shape or h.ndim!=1
            or p.shape!=h.shape or m.shape!=(len(u),len(p))
            or not np.issubdtype(h.dtype,np.integer) or not np.issubdtype(branch.dtype,np.integer)
            or not np.all((0<=branch)&(branch<len(q))) or not np.all((0<=h)&(h<q.shape[1]))):
        raise ValueError("Invalid array dimensions or identifiers")
    if (not np.all((0<=p)&(p<=1)) or not np.all((0<=q)&(q<=1))
            or not np.allclose(q.sum(axis=1),1.) or not np.isin(m,[0,1]).all()
            or not np.all(np.isfinite(u)&(u>=0))):
        raise ValueError("Invalid weights, profile probabilities, mask or test probabilities")
    pending=set(pending)
    if any(not isinstance(k,(int,np.integer)) or k<0 or k>=len(p) for k in pending):
        raise ValueError("Invalid job index")
    left=u[:,None]*q[branch]
    for k in sorted(pending):
        left[:,h[k]] *= (1-m[:,k]*p[k])
    return np.asarray([0. if j in pending else p[j]*(m[:,j]@left[:,h[j]])
                       for j in range(len(p))])


def example():
    """Both jobs are certain to return, but the profile is unknown."""
    args=([0],[1.],[[.5,.5]],[[1,1]])
    p=[1.,1.]
    first=gains(*args,[0,0],p)[0]
    same=gains(*args,[0,0],p,[0])[1]
    other=gains(*args,[0,1],p,[0])[1]
    return {"first":float(first),"both_require_X":float(first+same),
            "one_per_profile":float(first+other),"naive_in_both_cases":1-(1-.5)**2}


if __name__=="__main__":
    print(example())
