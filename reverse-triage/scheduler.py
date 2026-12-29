"""One-step value of information for alternative, sufficient records.

Rows represent distinct decisions. Columns represent record requests. The
caller supplies the exact eligibility mask. There is no target discovery or
deployment capability. This module does not learn or relax the mask.
"""
from __future__ import annotations

import numpy as np
from scipy.sparse import csc_matrix


class Coverage:
    """Greedy expected coverage for an equal-cost, single-round batch."""

    def __init__(self, eligibility):
        a = csc_matrix(eligibility, dtype=np.float64, copy=True)
        a.sum_duplicates()
        a.eliminate_zeros()
        if not np.all(a.data == 1.0):
            raise ValueError("Eligibility entries must be binary")
        self.n, self.m = a.shape
        self.by_case = a.tocsr()
        self.back = a.T.tocsr()
        self._cases, self._ptr = a.indices, a.indptr

    def cases(self, j: int) -> np.ndarray:
        """Case indices for one exact record scope."""
        return self._cases[self._ptr[j]:self._ptr[j + 1]]

    def residual(self, need, p, pending=()):
        """Discount a planned result in expectation only. Never close a case."""
        r = np.array(need, dtype=float, copy=True)
        p = np.asarray(p, dtype=float)
        if r.shape != (self.n,) or p.shape != (self.m,):
            raise ValueError("Vector dimensions must match the incidence matrix")
        if not np.all(np.isfinite(r) & (r >= 0)):
            raise ValueError("Invalid decision weights")
        if not np.all(np.isfinite(p) & (p >= 0) & (p <= 1)):
            raise ValueError("Invalid yield probabilities")
        for j in set(pending):
            if j < 0 or j >= self.m:
                raise IndexError("Invalid pending column")
            r[self.cases(j)] *= 1.0 - p[j]
        return r

    def batch(self, need, p, available, slots, pending=(), overlap=True):
        """Return new request IDs and the planning score at each selection.

        Only pending records due in this round should be passed in. When
        overlap=False the ablation ranks jobs once, ignoring other work.
        """
        p = np.asarray(p, dtype=float)
        available = np.array(available, dtype=bool, copy=True)
        pending = tuple(pending)
        if available.shape != (self.m,) or slots < 0:
            raise ValueError("Bad availability mask or batch size")
        r = self.residual(need, p, pending if overlap else ())
        available[list(pending)] = False
        mult = np.where(available, p, 0.0)
        chosen, scores = [], []
        gain = mult * (self.back @ r)
        for _ in range(slots):
            j = int(np.argmax(gain)) if gain.size else -1
            if j < 0 or gain[j] <= 0:
                break
            chosen.append(j)
            scores.append(float(gain[j]))
            mult[j] = 0.0
            if overlap:
                r[self.cases(j)] *= 1.0 - p[j]
                gain = mult * (self.back @ r)
            else:
                gain[j] = 0.0
        return chosen, scores

    def oldest(self, waiting, available, slots, age_order, record_order):
        """FIFO baseline. Retain sharing and avoid duplicate work per batch.

        Use an exogenous order of equally eligible sources. Each open case
        can nominate one request. All cases within the chosen record's scope
        wait for its outcome before they can nominate another request.
        """
        covered = np.zeros(self.n, dtype=bool)
        chosen = []
        if slots <= 0:
            return chosen
        for i in age_order[waiting[age_order]]:
            if covered[i]:
                continue
            j = self.by_case.indices[self.by_case.indptr[i]:self.by_case.indptr[i + 1]]
            valid = j[available[j]]
            if valid.size:
                pick = int(valid[np.argmin(record_order[valid])])
                chosen.append(pick)
                covered[self.cases(pick)] = True
            if len(chosen) >= slots:
                break
        return chosen

    def observed(self, completed):
        """Union of case sets from conclusive, verified records only."""
        routed = np.zeros(self.n, dtype=bool)
        for j in completed:
            routed[self.cases(j)] = True
        return routed
