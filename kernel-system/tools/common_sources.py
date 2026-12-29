#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Independent census of exact source agreement among binary identities."""
from collections import defaultdict
import csv
import hashlib
import io
import re


class Agreement:
    """Accumulate intersections from the individual DWARF indexes in ledger order."""
    def __init__(self):
        self.groups={}
        self.seen=set()

    def add(self,key,meta,index):
        if key in self.seen:
            raise ValueError("a build must contribute exactly once")
        self.seen.add(key)
        sources=index["sources"]
        mapped=defaultdict(set)
        for _,path,_,_,_,part in index["symbols"]:
            if path:
                mapped[part or ""].add(path)
        if set(mapped)-{""}-meta["modules"].keys():
            raise ValueError("function refers to a missing module")
        boot="bzImage" if meta.get("arch","x86_64")=="x86_64" else "Image"
        entries=[(meta["image"],boot,"","boot"),(meta["elf"],"vmlinux","","debug")]
        entries.extend((m["sha256"],name,name,"module") for name,m in meta["modules"].items())
        for token,part,component,kind in entries:
            if not re.fullmatch("[0-9a-f]{64}",token):
                raise ValueError("incomplete binary identity")
            current=mapped[component]
            if token not in self.groups:
                accepted={p:sources[p] for p in current if re.fullmatch("[0-9a-f]{64}",sources.get(p) or "")}
                self.groups[token]=[{},set(),set(),set(current),set(current),accepted]
            builds,parts,kinds,union,common,accepted=self.groups[token]
            builds[key]=None
            parts.add(part)
            kinds.add(kind)
            union.update(current)
            common.intersection_update(current)
            for p in list(accepted):
                if p not in common or sources.get(p)!=accepted[p]:
                    del accepted[p]

    def results(self):
        """One comparison per repeated SHA, one opportunity per artifact/path pair."""
        rows=io.StringIO(newline="")
        writer=csv.writer(rows,lineterminator="\n")
        writer.writerow(["sha256","kind","parts","builds","union_paths","missing_context",
                         "unverified_version","shared_paths","shared_path_list_sha256"])
        summary=dict(builds=len(self.seen),unique_binary_hashes=len(self.groups),repeated=0,
                     repeated_modules=0,contexts=0,usable=0,usable_modules=0,union=0,absent=0,
                     different=0,accepted=0,distinct_files=0)
        distinct=set()
        for h,(builds,parts,kinds,union,common,accepted) in sorted(self.groups.items()):
            if len(builds)<2:
                continue
            kind=" ".join(sorted(kinds))
            absent=len(union)-len(common)
            different=len(common)-len(accepted)
            names="".join(f"{accepted[p]}  {p}\n" for p in sorted(accepted)).encode()
            writer.writerow([h,kind," ".join(sorted(parts))," ".join(builds),len(union),absent,
                             different,len(accepted),hashlib.sha256(names).hexdigest()])
            summary["repeated"]+=1
            summary["repeated_modules"]+=int(kind=="module")
            summary["contexts"]+=len(builds)
            summary["usable"]+=int(bool(accepted))
            summary["usable_modules"]+=int(kind=="module" and bool(accepted))
            summary["union"]+=len(union)
            summary["absent"]+=absent
            summary["different"]+=different
            summary["accepted"]+=len(accepted)
            distinct.update(accepted.items())
        summary["distinct_files"]=len(distinct)
        if summary["union"]!=sum(summary[k] for k in ("accepted","absent","different")):
            raise ValueError("source agreement accounting")
        raw=rows.getvalue().encode()
        summary["csv_sha256"]=hashlib.sha256(raw).hexdigest()
        return summary,raw
