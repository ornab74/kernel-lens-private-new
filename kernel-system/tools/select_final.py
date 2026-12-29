#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compose disjoint source screens with at most one compiler policy.

Only training decisions, build identities, compiler evidence and predeclared
size constraints enter the selection. Fresh pairs are still required.
"""
from surface import ROOT, Surface, read, save, digest, tag, rfloat
from stack import combine, forecast
from learn import ledger
from pathlib import Path
import argparse
import re

INITIAL = ["mib","digits","smaps","batch","filemap"]
BACKENDS = ["guided","locality"]


def decide(root=ROOT):
    p=read(root/"config/compiler-policy.json")
    entries={e["build"]:e for e in ledger(root)}
    size=read(root/"builds/base/build.json")["text_bytes"]
    checks={}
    for n in INITIAL+["vmlookup"]+BACKENDS:
        entry=entries[n]["update"]
        if entry["role"]!="single":
            raise ValueError("invalid donor")
        decision=read(root/"models"/n/"screen.json")
        code=read(root/"builds"/n/"build.json")
        change=rfloat(100*(code["text_bytes"]/size-1))
        reasons=[]
        if not decision["gate"]:
            reasons.append("below training threshold")
        if decision["review"]:
            reasons.append("training regression flag")
        if n in BACKENDS:
            log=(root/"logs"/(n+"-build.log")).read_text(errors="replace")
            if not entry.get("feedback") or "audit" not in entry:
                reasons.append("incomplete compiler evidence")
            if re.search(r"(?:^|: )warning:|^warning:|^ERROR:",log,re.M|re.I):
                reasons.append("build diagnostics")
            if change>p["text_increase_limit_percent"]:
                reasons.append("text size limit")
            if n=="locality":
                inline=read(root/"results/locality/inline.json")
                if inline["accepted"]!=len(inline["units"]):
                    reasons.append("compiler diagnostics in targeted code")
        checks[n]=dict(training_pp=decision["train_total_pp"],primary_pp=decision["primary_median_pp"],
                       model=decision["model_hash"],screen=tag(decision),text_change_pct=change,
                       accepted=not reasons,reasons=reasons)
    eligible=[n for n in BACKENDS if checks[n]["accepted"]]
    best=max(eligible,key=lambda n:checks[n]["training_pp"]) if eligible else None
    chosen=[n for n in INITIAL+["vmlookup"] if checks[n]["accepted"]]+([best] if best else [])
    old=read(root/"config/actions.json")["stack"]["members"]
    return dict(policy=tag(p),checks=checks,compiler=best,selected=chosen,
                new_build=chosen!=old,pairs=p["pairs"])


def prepare(root=ROOT):
    decision=decide(root)
    save(root/"models/selection.json",decision)
    if not decision["new_build"]:
        return "stack"
    s=Surface(root)
    combine(s,"tuned",decision["selected"],"Follow-up combination",decision["pairs"])
    save(root/"models/tuned/forecast.json",forecast(s,"tuned"))
    return decision["compiler"] or "source"


if __name__=="__main__":
    print(prepare())
