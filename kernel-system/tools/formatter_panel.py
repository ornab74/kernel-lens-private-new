#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Connect the locked substitution forecasts with workload costs from the same boots."""
from counter_panel import publish
from formatter_transfer import POLICY, PRIOR, LOCK, AFTER, RESULT, SEQUENCE, LOG
from surface import ROOT, read, tag, cases

JOBS="results/formatter-kernel-jobs.csv"
BLOCKS="results/formatter-kernel-blocks.csv"
LABELS={"all":"All 35 jobs","monitor":"Monitoring","utilities":"Utilities",
        "other":"Outside monitoring and utilities","reserved":"Ten reserved jobs"}
MODELS={"zero":"Zero change","prior":"Two call rates","one":"One test","guarded":"One test with agreement check"}


def data(root=ROOT):
    policy,plan,lock,raw,after=[read(root/rel) for rel in (POLICY,PRIOR,LOCK,RESULT,AFTER)]
    rows=[r for r in cases() if r["split"]!="control"]
    if not (tag(policy)==plan["policy"] and tag(plan)==lock["design"] and tag(lock)==raw["locked"]
            and raw["model"]==lock["prediction"] and tag(raw)==after["after"]):
        raise ValueError("inconsistent formatter study chain")
    order=plan["order"]
    reserved=set(plan["split"]["reserved"])
    j=plan["model"]["selected"]
    if not (order==raw["primary"]==[r["id"] for r in rows] and len(order)==35
            and len(raw["trials"])==len(SEQUENCE) and set(raw["groups"])==set(LABELS)
            and order[j]==lock["job"]==plan["model"]["job"] and order[j] not in reserved
            and reserved=={r["id"] for r in rows if r["split"]=="holdout"}
            and after["count"]==len(order)+len(plan["split"]["train"])):
        raise ValueError("unexpected job order, training set or test set")
    jobs={}
    pred=lock["prediction"]
    for i,(name,row) in enumerate(zip(order,rows)):
        observed=raw["jobs"][name]
        jobs[name]=dict(title=row["title"],split=row["split"],group=row["group"],
                        selected=j==i,withheld=i in pred["skipped"],
                        rates=plan["target"][i],
                        estimates={m:pred[m][i] for m in MODELS},
                        correction=[pred["low"][i],pred["high"][i]],
                        kernel={k:v["cost_pct"] for k,v in observed["kernel"].items()},
                        total=observed["total"]["combined"]["cost_pct"],
                        below=observed["kernel"]["combined"]["below"])
    return dict(job=order[j],measured=pred["actual"],jobs=jobs,labels=LABELS,models=MODELS,
                errors=raw["errors"],groups=raw["groups"],events=lock["events"],
                comparisonEvents=raw["seven_pair_events"],prior=plan["model"]["folds"][0]["coefficients"],
                updated=after["coefficients"],training=len(plan["split"]["train"]),
                count=after["count"],lock=tag(lock),results=tag(raw))


def rows(d):
    for k,r in d["jobs"].items():
        y=r["kernel"]["combined"]
        estimates={m+"_pct":v for m,v in r["estimates"].items()}
        errors={m+"_absolute_error_pp":abs(v-y) for m,v in r["estimates"].items()}
        yield dict(job=k,title=r["title"],group=r["group"],split=r["split"],probe=r["selected"],
                   wrapper_per_100=r["rates"][0],other_per_100=r["rates"][1],**estimates,
                   correction_low_pp=r["correction"][0],correction_high_pp=r["correction"][1],
                   sign_conflict=r["withheld"],measured_kernel_pct=y,measured_total_pct=r["total"],
                   lower_blocks=r["below"],standalone_replacement_pct=r["kernel"]["replacement"],
                   interaction_pp=r["kernel"]["interaction"],**errors)


def blocks(root):
    study=read(root/RESULT)
    jobs=["noop",*study["primary"]]
    for i,order in enumerate(SEQUENCE):
        for pos,key in enumerate(order):
            folder=f"{LOG}/group-{i+1:02d}-{key}"
            trial=read(root/"logs"/folder/"trial.json")
            if (tag(trial)!=study["trials"][i][key] or list(trial["cases"])!=jobs or
                    trial["image"]!=read(root/"builds"/key/"build.json")["image"]):
                raise ValueError("different measurement trial "+folder)
            for name in jobs:
                v=trial["cases"][name]
                yield dict(block=i+1,submit_order=pos+1,build=key,job=name,kernel=v["kernel"],
                           user=v["user"],total=v["kernel"]+v["user"],image_sha256=trial["image"],
                           trial="logs/"+folder+"/trial.json")


def export(root=ROOT,check=False):
    doc=data(root)
    publish(root/JOBS,list(rows(doc)),check)
    publish(root/BLOCKS,list(blocks(root)),check)
    return doc


def report(root,parts,table):
    d=export(root)
    groups=d["groups"]
    k=groups["all"]["kernel"]
    total=groups["all"]["total"]["combined"]
    job=d["jobs"][d["job"]]
    def pct(v):
        return f"{v['cost_pct']:+.3f}%"
    def change(v):
        return f"{pct(v)} ({v['below']}/7)"
    parts+=["## How much did the new formatter change a running kernel?","",
            "Five x86-64 kernels ran the same 35 jobs in each of seven groups. "
            "Two changed only the decimal helper. Two also changed the network and mapping reports. "
            "A fifth kept the release source intact. Each group used fresh guests and identical inputs.","",
            f"Replacing the first digit edit in the three-file patch changed the combined kernel instruction "
            f"count by **{pct(k['combined'])}**. The seven changes ranged from {k['combined']['minimum']:+.3f}% "
            f"to {k['combined']['maximum']:+.3f}%. Including userspace, the change was **{pct(total)}**. "
            "These are emulated instruction counts. The native helper timings above cover much less work.","",
            "The first two comparisons use the release as reference. The third and fourth replace the first digit edit "
            "with the paired write. Parentheses count groups with lower kernel cost. "
            "The interaction subtracts the standalone replacement from the replacement in the three-file patch "
            "using the same release denominator for both. A negative value means greater savings in combination.",""]
    table(["Group","Paired write vs release","Three edits vs release","Replacement alone",
           "Replacement with other edits","Interaction, pp"],
          [[label,*(change(m[n]) for n in ("pairwrite","reportpair","replacement","combined")),
            f"{m['interaction']['cost_pct']:+.3f}"] for key,label in LABELS.items() for m in [groups[key]["kernel"]]])
    pct_budget=100*d["events"]/d["comparisonEvents"]
    skipped=sum(v["withheld"] for v in d["jobs"].values())
    parts+=["### Did the first workload improve the forecasts?","",
            f"Earlier traces split formatting calls into calls through the wrapper and calls made directly. "
            f"Using {d['training']} training workloads, the model chose **{job['title']}** (`{d['job']}`) "
            f"for a single paired check. It predicted {job['estimates']['prior']:+.3f}% and observed {d['measured']:+.3f}% "
            f"in that check. The probe used {d['events']:,} instructions across the two measured intervals "
            f"({pct_budget:.3f}% of the later seven complete pairs for those two kernels). "
            "This ratio excludes boot, tracing, compilation, earlier trials and the other three kernels.","",
            f"The agreement check skipped {skipped} other jobs because leaving out one training case at a time "
            "gave opposing updates. The comparison uses mean absolute error in percentage points. "
            "Every job gets equal weight, including jobs where neither helper ran.",""]
    table(["Forecast","Ten reserved jobs","All 34 jobs outside the probe"],
          [[label,f"{d['errors']['reserved'][key]:.4f}",f"{d['errors']['other_jobs'][key]:.4f}"]
           for key,label in MODELS.items()])
    by_job=sorted(d["jobs"].items(),key=lambda v:-abs(v[1]["kernel"]["combined"]))
    parts+=["The six largest absolute changes in the replacement comparison appear below. "
            "Selection by observed magnitude makes this table descriptive. All workloads appear in the download.",""]
    table(["Workload","Split","Before test","With agreement check","Observed","Lower cost","Including userspace"],
          [[r["title"],r["split"],f"{r['estimates']['prior']:+.3f}%",f"{r['estimates']['guarded']:+.3f}%",
            f"{r['kernel']['combined']:+.3f}%",f"{r['below']}/7",f"{r['total']:+.3f}%"] for _,r in by_job[:6]])
    parts+=[f"After scoring, the model refit both coefficients on {d['count']} observations. "
            "The locked predictions remain separate from that update.","",
            "[Study design](METHODS.md#transferring-the-edit-between-kernel-contexts) · "
            "[Locked forecasts](models/formatter-transfer/forecast.json) · [Per-job results]("+JOBS+") · "
            "[All five raw counts per group]("+BLOCKS+") · [Post-test model](models/formatter-transfer/updated.json) · "
            "[Combined patch](review/linux-6.12.123-reportpair.patch)",""]


if __name__=="__main__":
    print(export()["errors"])
