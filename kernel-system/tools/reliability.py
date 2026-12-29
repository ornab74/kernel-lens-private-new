#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Learn which of the link-order proposals have earned enough prior support."""
from collections import Counter
from surface import tag, save, read

def group(method):
    return "family" if method in ("family","both") else "neighbors"


def local_path(name, arch):
    if not name or name.startswith("@build/"):
        return False
    if name.startswith("arch/"):
        folder={"x86_64":"x86","arm64":"arm64","riscv64":"riscv"}.get(arch)
        return name.startswith("arch/"+folder+"/") if folder else False
    return True


class Filter:
    def __init__(self,policy):
        self.policy=policy
        self.stats={g:Counter(total=0,errors=0,recent_total=0,recent_errors=0)
                    for g in policy["evidence_classes"]}

    def state(self):
        rule=self.policy
        result={}
        for g,v in self.stats.items():
            reasons=[]
            if v["total"]<rule["minimum_previous_answers"]:
                reasons.append("few earlier examples")
            if 100*v["errors"]>v["total"]*rule["maximum_historical_error_percent"]:
                reasons.append("historical error")
            if 100*v["recent_errors"]>v["recent_total"]*rule["maximum_recent_error_percent"]:
                reasons.append("recent error")
            result[g]=dict(v,allow=not reasons,reasons=reasons)
        return result

    def select(self,answers,arch):
        # No label or label dictionary enters the filtering decision.
        state=self.state()
        kept={i:row[0] for i,row in answers.items()
              if local_path(row[0],arch) and state[group(row[1])]["allow"]}
        return state,kept

    def evaluate(self,entry,arch,identities,answers,targets):
        before,kept=self.select(answers,arch)
        fingerprint=tag([[i,p] for i,p in sorted(kept.items())])
        new={k:Counter(total=0,errors=0) for k in self.stats}
        tests=issued=wrong=avoided=lost=0
        for i,(proposal,method,*_) in answers.items():
            actual=targets.get(identities[i])
            if not actual:
                continue
            tests+=1
            if not proposal:
                continue
            family=group(method)
            fail=proposal!=actual
            new[family]["total"]+=1
            new[family]["errors"]+=int(fail)
            if i not in kept:
                avoided+=int(fail)
                lost+=int(not fail)
                continue
            issued+=1
            wrong+=int(fail)
        for g,change in new.items():
            acc=self.stats[g]
            acc.update(change)
            if change["total"]>=self.policy["recent_block_minimum"]:
                acc["recent_total"]=change["total"]
                acc["recent_errors"]=change["errors"]
        return dict(build=entry["build"],ledger=entry["hash"],policy=tag(self.policy),
                    phase="design replay" if entry["build"] in self.policy["design_revisions"] else "later revision",
                    prior=before,after=self.state(),predictions=fingerprint,observations=new,
                    tested=tests,offered=issued,correct=issued-wrong,errors=wrong,abstained=tests-issued,
                    wrong_withheld=avoided,correct_withheld=lost)

    def audit(self,root,key,item,check):
        path=root/"analysis/reliability"/(key+".json")
        if check:
            if read(path)!=item:
                raise ValueError("different location filtering replay for "+key)
        else:
            save(path,item)
