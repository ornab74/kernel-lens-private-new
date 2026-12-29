"""Use a frozen invoice predicate without running any earlier application."""
from dataclasses import dataclass
import numpy as np
from shared import digits,load
from policies import Rule,answers,verdict

@dataclass
class Frozen:
    config: dict
    arrays: dict

    @classmethod
    def load(cls,folder):
        spec=load(folder/'rule.json')
        with np.load(folder/'learned.npz',allow_pickle=False) as f:
            arrays={k:f[k] for k in f.files}
        return cls(spec,arrays)

    def expected(self,profile,amount,scope):
        if type(profile) is not int or not 0<=profile<len(self.config['profiles']):
            return None, "unknown profile"
        info=self.config["profiles"][profile]
        if scope!=info['scope']:
            return None, "different rendering environment"
        if not info['released']:
            return None, info["reason"]
        try:
            seq=digits(amount)
        except ValueError:
            return None, "different invoice format"
        axes=self.arrays[f"slot{profile}"]
        lookup=self.arrays[f"table{profile}"]
        vals=np.array(seq,dtype=np.uint8)[axes]
        out=lookup[vals,np.arange(len(axes))]
        # Optional follow-up, only for identified interacting pixels.
        for entry in info.get("pairs",[]):
            j=entry["left"]
            out[entry["index"]]=entry["table"][seq[j]][seq[j+1]]
        return out.reshape(40,200), "supported"

    def check(self,profile,amount,scope,observed,policy="fixed"):
        plane,why=self.expected(profile,amount,scope)
        if plane is None:
            return 'REVIEW',why
        if not isinstance(observed,np.ndarray) or observed.dtype!=np.uint8 or observed.shape!=(40,200):
            return 'REVIEW','missing or invalid observation'
        rules=[Rule(**r) for r in self.config['policies'].get(policy,{}).get('rules',[])]
        if not rules:
            return 'REVIEW','no consistent policy'
        result=verdict(rules,answers(plane,observed))
        msg={"PASS":"matches scoped requirement","FAIL":"violates scoped requirement",
             "REVIEW":"remaining rules disagree"}
        return result,msg[result]
