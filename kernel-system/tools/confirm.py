#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Execute a locked composite in fresh paired guests. Store every result."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import argparse
from surface import Surface, ROOT, compare_runtime, tag, trial, save, read, amount
from learn import summary, units, identity, signed_delta
from run import boot
from stack import forecast


def plan(s, key):
    root = s.root
    target = root / "models" / key
    f = read(target / "forecast.json")
    if forecast(s,key) != f:
        raise ValueError("different forecast or donor models")
    build = identity(root, key)
    if build["changed"] != sorted(f["spec"]["files"]):
        raise ValueError("unregistered patch set")
    unit = units(root, key)
    order = [["base", "change"] if i % 2 == 0 else ["change", "base"]
             for i in range(f["spec"]["pairs"])]
    if key=="tuned":
        from components import design
        controls=design(s,build,len(order))
        if controls:
            return dict(key=key,order=controls["order"],forecast=tag(f),image=build["image"],
                        baseline=s.baseline[0]["image"],units=tag(unit),controls=controls,parallel=2)
    if key=="adapted":
        old=identity(root,"tuned")
        if old["changed"]!=build["changed"] or old["config"]!=build["config"]:
            raise ValueError("different source or config in refreshed comparison")
        for i,row in enumerate(order):
            row.insert(i%3,"previous")
        return dict(key=key,order=order,forecast=tag(f),image=build["image"],
                    baseline=s.baseline[0]["image"],previous=old["image"],units=tag(unit),parallel=3)
    return dict(key=key, order=order, forecast=tag(f), image=build["image"],
                baseline=s.baseline[0]["image"], units=tag(unit), parallel=2)


def execute(key, runtime, root=ROOT):
    s = Surface(root)
    lock = plan(s,key)
    from memory import freeze
    freeze(key,root)
    target = root / "models" / key
    save(target / "confirmation.json", lock)
    print("locked", key, tag(lock), flush=True)
    def run(i, role):
        build = lock.get("controls",{}).get("roles",{"base":"base","change":key,"previous":"tuned"})[role]
        path = f"{key}/p{i:02d}-{role}"
        dest = root / "logs" / path
        if not (dest / "trial.json").exists():
            boot(root / "builds" / build / "bzImage", runtime, dest, "measure", timeout=5400)
        t = trial(root, build, path)
        compare_runtime(s.baseline[0],t)
        return t
    b, c = [], []
    with ThreadPoolExecutor(lock["parallel"]) as pool:
        for i,order in enumerate(lock["order"],1):
            futures = {k:pool.submit(run,i,k) for k in order}
            b.append(futures["base"].result())
            c.append(futures["change"].result())
            for name in order:
                futures[name].result()
            print(key, "pair", i, "reduction %",
                  round(float(signed_delta(amount(b[-1],s.ids).sum(),
                                           amount(c[-1],s.ids).sum())),4), flush=True)
    stats,_ = summary(s,key,c,b,paired=True)
    print(key, "all",stats["all"], "review",stats["review"],flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("key")
    ap.add_argument("runtime",type=Path)
    args=ap.parse_args()
    execute(args.key,args.runtime)
