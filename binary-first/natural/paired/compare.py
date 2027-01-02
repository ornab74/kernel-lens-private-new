"""Produce a matched first-answer report from the two saved configurations."""
from argparse import ArgumentParser
from collections import Counter
from statistics import median

from shared import check,filehash,record
from .collect import BASE,HERE,load,read,requests,validate

LABELS = {"original":"Primary","paraphrase":"Rephrased","negative":"Decision only",
          "supplement":"Supplement","interactive":"Interactive"}
REFERENCES = {"study":"autonomous/native.json","extra":"autonomous-native.json","live":"local-native.json"}


def match(name,panel,text):
    folder = BASE/panel
    summary = read(folder/REFERENCES[panel])
    original = folder/"observations"/(name+"-1.json")
    collection = folder/"observations"/"collection.json"
    key = {"study":"collection","extra":"evidence","live":"source"}[panel]
    check(summary[key]==filehash(collection) and read(collection)["records"][original.name]==filehash(original),
          "different 9B source")
    row = read(original)
    check(row["index"]==1 and row.get("name",row.get("task"))==name,"not the first answer")
    validate(row["model"],panel,text,False)
    q = summary["answers"][name]
    answer = q["raw"][0] if panel=="live" else q["attempts"][0] if panel=="study" else q[0]
    raw = row["selection"]["raw"] if panel=="live" else row["outcome"]
    if panel!="live":
        check(answer["payload"]==row["model"]["payload"] and answer["visible"]==raw["status"],"answer drift")
    if "image" in answer:
        check(raw["image"]==answer["image"], "different first image")
    return row["model"],dict(answer,visible=raw["status"])


def outcome(q):
    if q["solved"]:
        return "pass"
    return "held-out failure" if q["visible"]=="MATCH" else q["visible"].lower()


def paired(rows):
    w = Counter((a["solved"],b["solved"]) for _,_,a,b in rows)
    return (w[True,True],w[True,False],w[False,True],w[False,False])


def report():
    small = load()
    latest = {kind:read(HERE/(kind+"-native.json"))["answers"] for kind in ("batch","live")}
    groups = {k:[] for k in LABELS}
    times,detail = [],[]
    for name,panel,group,target,text,_ in requests():
        a = latest["live" if panel=="live" else "batch"][name]
        check(a["group"]==group and a["panel"]==panel and a["target"]==target,"incorrect comparison")
        four = small[name]
        nine,b = match(name,panel,text)
        check(four["guide"]==nine["guide"] and four["request"]==nine["request"],"mismatched inputs")
        groups[group].append((four,nine,a,b))
        if group!="negative":
            check(a["assigned"]==b["assigned"],"different test count")
        detail.append(f'| [{name}](observations/{name}.json) | {LABELS[group]} | {outcome(a)} | '
                      f'[{outcome(b)}](../{panel}/observations/{name}-1.json) | '
                      f'{four["elapsed_ns"]/1e9:.1f} | {nine["elapsed_ns"]/1e9:.1f} |')
    lines = ["# Both archived models on the same requests","",
             "This [follow-up](PLAN.md) counts each **first, unedited response**. For a program, pass means "
             "correct on every assigned case. Decision-only requests ask for a specific clarification or refusal. "
             "The four rephrasings repeat existing tasks. Counts exclude every retry, edit and translation.","",
             "| Panel | Requests | 4B pass | 9B pass | Both | Only 4B | Only 9B | Neither |",
             "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for key,rows in groups.items():
        both,left,right,neither = paired(rows)
        lines.append(f"| {LABELS[key]} | {len(rows)} | {both+left} | {both+right} | {both} | "
                     f"{left} | {right} | {neither} |")
        calls = [[q[i] for q in rows] for i in (0,1)]
        times.append(f"| {LABELS[key]} | "+" | ".join(
            [f'{median(m["elapsed_ns"] for m in call)/1e9:.1f}' for call in calls]+
            [f'{sum(m["usage"]["completion_tokens"] for m in call):,}' for call in calls])+" |")
    lines.extend(["","## Measured inference costs","",
        "Times are client-observed medians per first response, in seconds. Token counts are totals. Four "
        "workers share the CPU. The 9B model can deliberate for up to 2,048 of its 3,600 completion tokens "
        "and its first requests can overlap retries. The 4B instruction model uses the entire allowance for "
        "the final response. Sampling, contention, tokenization and training differ. These measurements "
        "cannot isolate parameter count or predict time on another computer.","",
        "| Panel | 4B seconds | 9B seconds | 4B tokens | 9B tokens |","|---|---:|---:|---:|---:|",
        *times,"","## Tests of accepted 4B programs","",
        "The fresh runs count native and four new C builds on the separate replication inputs. Times in "
        "milliseconds are medians of 24 measured rounds. Each execution uses the complete workload, including "
        "process creation. The execution columns for C use the labelled form. See the "
        "[9B scorecard](../SCORECARD.md) for the earlier catalogs.","",
        "| Program | Tests | C tests | Fresh runs passed | Write ELF | Recover C | Native | GCC | TinyCC |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|"])
    count = 0
    for kind in ("batch","live"):
        results = read(HERE/(kind+"-replication.json"))["results"]
        times = read(HERE/(kind+"-timings.json"))["median_ns"]
        solved = {k for k,v in latest[kind].items() if v["group"]!="negative" and v["solved"]}
        check(solved==set(results)==set(times),"eligible set changed")
        count+=len(solved)
        for name in sorted(solved):
            n = latest[kind][name]["assigned"]
            data = list(results[name].values())
            good = sum(v["ok"] for v in data)
            all_runs = sum(v["ok"]+v["failed"]+v["timeout"] for v in data)
            fields = ("write_direct","recover","run_direct","run_gcc","run_tcc")
            values = " | ".join(f"{times[name][p]/1e6:.3f}" for p in fields)
            lines.append(f"| [{name}](generated/{name}) | {n} | {4*n} | {good:,}/{all_runs:,} | {values} |")
    if count==0:
        lines.append("| No qualifying applications | 0 | 0 | – | – | – | – | – | – |")
    lines.extend(["","## Each first response","",
                  "Links in the first and fourth columns lead to the two saved transcripts. Times are seconds.","",
                  "| 4B reply | Panel | 4B result | 9B reply and result | 4B time | 9B time |",
                  "|---|---|---|---|---:|---:|",*detail,""])
    return "\n".join(lines).encode()


if __name__=="__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--create",action="store_true")
    args = parser.parse_args()
    record(HERE/"RESULTS.md",report(),args.create)
    print("Checked all 42 first-response pairs")
