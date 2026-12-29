"""Compare the conditional backward pass to enumeration over complete worlds."""
import itertools
import unittest
import numpy as np
from planning import example, gains


class PlanningChecks(unittest.TestCase):
    def test_shared_requirement(self):
        observed=example()
        self.assertEqual(observed,dict(first=.5,both_require_X=.5,one_per_profile=1.,
                                       naive_in_both_cases=.75))

    def test_enumerated_gain(self):
        # Cases 0 and 1 share a single branch state in every possible world.
        branch=np.array([0,0,1])
        u=np.array([1.,3.,1.5])
        q=np.array([[.2,.8],[.75,.25]])
        m=np.array([[1,1,1,0],[1,0,1,1],[0,1,1,1]])
        h=np.array([0,1,0,1])
        p=np.array([.75,.8,.95,.6])
        def value(chosen):
            result=0.
            for state in itertools.product([0,1],repeat=2):
                assignment=np.array(state)
                mass=q[0,state[0]]*q[1,state[1]]
                for bits in itertools.product([0,1],repeat=len(chosen)):
                    active=np.zeros(4,bool)
                    weight=mass
                    for k,bit in zip(chosen,bits):
                        weight *= p[k] if bit else 1-p[k]
                        active[k]=bit
                    ok=(m & active & (assignment[branch,None]==h)).any(axis=1)
                    result+=float(weight*(ok@u))
            return result
        for size in range(4):
            for pending in itertools.combinations(range(4),size):
                got=gains(branch,u,q,m,h,p,pending)
                base=value(pending)
                for j in range(4):
                    expected=0 if j in pending else value(pending+(j,))-base
                    self.assertAlmostEqual(got[j],expected)

    def test_certain_profiles_collapse_to_old_rule(self):
        b=[0,0,1]
        q=np.eye(2)
        m=np.ones((3,3))
        p=[.8,.6,.7]
        got=gains(b,[1,2,3],q,m,[0,0,1],p,[0])
        np.testing.assert_allclose(got,[0,.6*3*.2,.7*3])

    def test_fail_on_bad_data(self):
        with self.assertRaises(ValueError):
            gains([0],[1.],[[.7,.8]],[[1]],[1],[.5])
        with self.assertRaises(ValueError):
            gains([0],[1.],[[.7,.3]],[[1]],[2],[.5])
        with self.assertRaises(ValueError):
            gains([0],[1.],[[.7,.3]],[[1]],[1],[.5],[-1])


if __name__=="__main__":
    unittest.main()
