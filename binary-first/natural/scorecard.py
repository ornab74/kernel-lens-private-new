"""Recalculate the public tables from raw answers, verified catalogs and timing summaries."""
from argparse import ArgumentParser
from collections import Counter
from statistics import median

from shared import ROOT,check,record
from viewer.bundle import data,read

TRACKS = dict(original="Primary",paraphrase="Rephrased",negative="Decision only",
              autonomous="Supplement",interactive="Interactive")
GROUPS = {"assistant":"Assistant · batch","autonomous":"Local · primary and rephrased",
          "supplement":"Local · supplement","repairs":"Search variants","live-assistant":"Assistant · interactive",
          "live-local":"Local · interactive selection","dialect":"Counted-loop examples"}
FILES = {"original":"study","paraphrase":"study","negative":"study","autonomous":"extra","interactive":"live"}
TARGET = ROOT/"SCORECARD.md"


def table(columns,rows):
    def display(r):
        check(len(r)==len(columns),"table width")
        return "| "+" | ".join(str(part).replace("|",r"\|").replace("\n"," ") for part in r)+" |"
    return "\n".join([display(columns),display(["---"]*len(columns)),*map(display,rows)])


def ms(ns):
    return f"{ns/1e6:,.3f}"


def number(n):
    return f"{n:,}"


def ratio(r):
    return f'{r["estimate"]:.3f} [{r["low"]:.3f}, {r["high"]:.3f}]'


def attempt(a):
    if a["solved"]:
        return "pass"
    return "held-out failure" if a["decision"]=="MATCH" else a["decision"].lower()


def selection(q):
    return {"repair":"edited","model":"unchanged"}.get(q["method"],q["method"])+(" ✓" if q["solved"] else "")


def prompts(rows):
    details,tally,cost = [],[],[]
    for track,label in TRACKS.items():
        tests = [row for row in rows if row["track"]==track]
        ends = [q["attempts"][-1] for q in tests]
        valid = sum(s["decision"]=="MATCH" for s in ends)
        tally.append([label,len(tests),sum(len(r["attempts"]) for r in tests),
                      sum(q["attempts"][0]["solved"] for q in tests),sum(s["solved"] for s in ends),
                      valid if track!="negative" else "–",
                      sum(s["decision"]=="MATCH" and not s["solved"] for s in ends) if track!="negative" else "–"])
        for row in tests:
            steps = row["attempts"]
            last = steps[-1]
            path = FILES[track]+"/observations/"+row["name"]+"-1.json"
            name = f'[{row["name"]}]({path})'
            edit = row.get("edits")
            before,after = "–","–"
            if edit:
                before,after = [selection(edit[k]) for k in ("early","late")]
            elif "selected" in row:
                before = selection(row["selected"])
            details.append([label,name,len(steps),attempt(steps[0]),attempt(last),before,after,
                            f'{sum(s["ns"] for s in steps)/1e9:,.1f}'])
    for panel in ("study","extra","live"):
        receipt = read(panel+"/observations/collection.json")
        answers = [read(panel+"/observations/"+f)["model"] for f in receipt["records"]]
        n = sum(r["usage"]["completion_tokens"] for r in answers)
        wall = receipt["final_invocation_ns"] if receipt["invocations"]==1 else 0
        cost.append([f"[{panel}]({panel}/observations/collection.json)",len(answers),number(n),
                     f'{median(r["elapsed_ns"] for r in answers)/1e9:,.1f}',
                     f'{wall/1e9:,.1f}' if wall else "interrupted",f'{n*1e9/wall:.3f}' if wall else "–"])
    check(sum(r[1] for r in cost)==sum(len(q["attempts"]) for q in rows),"answer count")
    return [
        "## What the 9B model produced",
        "The model saw the manual and request first. An accepted program must pass every assigned test. "
        "The decision-only panel requires a specific clarification or refusal. The first and last raw columns "
        "give counts of successful requests before any edits. Rephrasings repeat existing tasks.",
        table(["Panel","Requests","Replies","First raw","Last raw","Last matches two examples","Fails later"],tally),
        "The language server could handle four requests concurrently. Completion tokens include the model’s "
        "deliberation. The response records store the final answer. The last column is "
        "aggregate throughput over elapsed collection time, including the visible checks. Timings are specific "
        "to this shared CPU host and can include contention from other verification work.",
        table(["Collection","Calls","Completion tokens","Median call (s)","Elapsed (s)","Tokens/s"],cost),
        "### Per request",
        "Each name links to the first recorded response. Early and late refer to [two search policies](repair/PLAN.md). "
        "Only the early column applies to [interactive selection](live/SELECTION.md). A tick marks a fully "
        "verified selection. The time column sums the request’s measured language calls. Do not sum across rows "
        "to infer total wall time.",
        table(["Panel","Request","Calls","First raw","Last raw","Early","Late","Model (s)"],details)]


def edits():
    report = read("repair/native.json")
    rows = []
    for group,label in (("original","Primary"),("paraphrase","Rephrased"),("additional","Supplement"),("all","All requests")):
        q = report["totals"][group]
        for mode in ("early","late"):
            r = q[mode]
            check(r["solved"]==q["baseline"]+r["gain"]-r["loss"],"edit arithmetic")
            rows.append([label,mode,q["count"],q["baseline"],r["solved"],r["gain"],r["loss"],r["overfit"],
                         r["saved_calls"],number(r["saved_tokens"]),number(r["interpreted"]),f'{r["cpu_ns"]/1e9:.3f}'])
    translations = read("dialect/native.json")["answers"]
    records = read("dialect/selection.json")["answers"]
    separate = [[name,"format",f'{q["passed"]}/{q["assigned"]}',len(records[name]["changes"]),
                 f'{records[name]["language_ns"]/1e9:.1f}'] for name,q in translations.items()]
    return [
        "## What automatic changes accomplished",
        "Each policy uses exactly the recorded responses, in order. Gains and losses are paired with the last "
        "raw response. An overfit is any selected candidate that passes both examples but fails a withheld test. "
        "Avoided calls and tokens are counterfactual savings on these transcripts. CPU seconds cover search only.",
        table(["Panel","Policy","N","Baseline","Solved","Gained","Lost","Overfit","Calls avoided","Tokens avoided",
               "Interpreted","Search CPU (s)"],rows),
        "### Separate notation experiment",
        "The [two examples](dialect/PLAN.md) were selected after seeing syntax errors. Translation uses the first "
        "answer only. An ordinary retry may also solve the request. We exclude this development intervention from "
        "the search-policy and raw-response scores.",
        table(["Request","First decision","Tests after translation","Converted constructs","First model call (s)"],separate)]


def category(a):
    if a.get("live"):
        return "live-assistant" if a["source"]=="assistant" else "live-local"
    return {"search":"repairs","dialect":"dialect","assistant":"assistant",
            "autonomous":"supplement"}.get(a["source"],"autonomous")


def evidence(apps):
    rows,details = [],[]
    copy_count = Counter()
    failures = []
    names = {a["key"] for a in apps}
    check(len(names)==len(apps),"duplicate keys")
    for group,label in GROUPS.items():
        chosen = [a for a in apps if category(a)==group]
        if group=="dialect":
            inventory = read("dialect/replication.json")["results"]
        else:
            entries = read("replication/results/"+group+".json")["applications"]
            inventory = {k:read("replication/results/"+group+"/"+k+".json")["results"] for k in entries}
        check({a["name"] for a in chosen}==set(inventory),"replication joins "+group)
        correct = total = fully = 0
        for name,program in inventory.items():
            check(len(program)==5,"implementation count")
            complete = True
            for build,q in program.items():
                correct+=q["ok"]
                total+=q["ok"]+q["failed"]+q["timeout"]
                if q["first"]:
                    complete = False
                    failures.append([label,name,build,q["first"]["index"],q["failed"],q["timeout"]])
            fully+=complete
        assigned = sum(a["cases"] for a in chosen)
        rows.append([label,len(chosen),number(assigned),number(4*assigned),number(total//5),
                     f"{correct:,}/{total:,}",fully])
        for a in chosen:
            copy_count[a["sha"]]+=1
            t = a["time"]
            n = t["median_ns"]
            details.append([label,a["name"],a["cases"],number(a["workload"]["size"]),
                            *[ms(n[k]) for k in ("predict","write_direct","recover","run_direct","run_gcc","run_tcc")],
                            ratio(t["ratios"]["native_over_gcc"])])
    text = [
        "## Programs that passed the assigned suite",
        f'**{len(apps)} program variants, {len(copy_count)} distinct ELF digests and '
        f'{len({a["target"] for a in apps})} different tasks.** A variant is a verified response or edit. '
        "The same task can occur in multiple rows. C checks count one comparison per input or session on each "
        "of two forms with each compiler. Extra inputs count per variant. Fresh runs include the native file and "
        "all four C builds. Fully exact means that all five matched on all new inputs.",
        table(["Catalog","Variants","Assigned","C checks","Extra inputs","Fresh runs passed","Fully exact"],rows),
        "The [fresh data](replication/registry.json) contain 102,400 different task-input pairs, including "
        "4,096 interactive sessions. All methods use the same references. Testing the same input on another "
        "implementation does not increase the number of independent inputs."]
    if failures:
        text.extend(["### Fresh failures",table(["Catalog","Name","Build","First index","Failures","Timeouts"],failures)])
    text.extend([
        "## Individual workloads",
        "Milliseconds, median of 24 measured rounds. Predict measures code bytes from an existing typed plan. "
        "Write includes parsing the answer, producing the executable, decoding it and reading the file back. "
        "Recover measures the labelled C reader. These timers overlap. The last three execution times use "
        "separate processes and the same complete input stream. The ratio compares the direct image with "
        "the full labelled C build from GCC. A value below one favors the direct image.",
        table(["Catalog","Name","Cases","Input B","Predict","Write","Recover","Direct","GCC","TinyCC",
               "Direct/GCC [95%]"],details)])
    return text


def costs():
    source = (("study","Primary"),("extra","Supplement"),("repair","Search"),
              ("live","Interactive"),("dialect","Loop translation"))
    table1,table2,latency = [],[],[]
    workload = 0
    for part,title in source:
        measurements = read(part+"/timing-results.json")
        workload+=measurements["measured_executions"]
        for label,m in measurements["groups"].items():
            if label=="all" or not m["programs"]:
                continue
            n = m["median_of_median_ns"]
            tag = f"[{title} · {label}]({part}/timing-results.json)"
            tables = [tag,m["programs"]]
            table1.append([*tables,ms(n["write_direct"]),ms(n["build_gcc"]),ms(n["build_tcc"]),
                           ratio(m["direct_over_teacher"])])
            table2.append([*tables,*[ms(n[k]) for k in ("run_direct","run_gcc","run_tcc")],
                           ratio(m["native_over_gcc"]),m["native_over_gcc"]["lower_time"],
                           ratio(m["native_over_tcc"])])
            if part=="live":
                latency.append([label,m["programs"],*[f'{n[k+"_direct"]/1e3:,.2f}' for k in ("first","p50","p95","p99")],
                                ratio(m["p50_over_gcc"]),ratio(m["p99_over_gcc"])])
    packed = read("portable/latency.json")
    rows = [[GROUPS[g],ms(v["process_ns"]),ms(v["verified_file_ns"])] for g,v in packed["group_medians_ns"].items()]
    timing = read("study/timing-results.json")
    host = timing["host"]
    return [
        "## Creation and runtime by group",
        f'The host reports {host["cpu"]} running Linux {host["linux"]}. These groups account for '
        f'**{workload:,} measured application executions**, including separate open-pipe sessions. '
        "The [24-round protocol](study/TIMING.md) uses one pinned CPU and two discarded warmups. "
        "Times are medians of per-program medians. Ratios are geometric means of within-program median "
        "paired ratios. The brackets give 95% moving-block bootstrap intervals over rounds, conditional on "
        "the particular tasks and measurement host. They do not capture uncertainty about future tasks.",
        "### Creation after the answer is available",
        "Milliseconds. The writer uses a prebuilt library. GCC and TinyCC each build the entire labelled C "
        "file including its support code. The teacher is the earlier instruction-level writer. "
        "The [cached comparison](cached/PLAN.md) below changes the build boundary.",
        table(["Group","Programs","Write ELF","Full GCC","Full TinyCC","Write/teacher [95%]"],table1),
        "### Whole processes",
        "Milliseconds including startup, pipes and exit. The wins column counts median paired direct/GCC ratios below one.",
        table(["Group","Programs","Direct","GCC","TinyCC","Direct/GCC [95%]","Wins","Direct/TinyCC [95%]"],table2),
        "### Open-pipe replies",
        "Microseconds for the direct images. Each session reports the first response separately. Percentiles "
        "for remaining replies use round-trip times measured by the host. They include scheduling and pipes.",
        table(["Selection","Programs","First","p50","p95","p99","p50 direct/GCC [95%]","p99 direct/GCC [95%]"],latency),
        "### Small portable writer",
        f'The batch [portable study](portable/latency.json) used {packed["trials"]:,} measured emissions from '
        "preparsed plans. First column of timings includes process startup and reading the generated bytes. "
        "The second also includes decoding, plan comparison, file output and reading it back. Units are milliseconds.",
        table(["Group","Process","Through file check"],rows)]


def control():
    info = read("cached/summary.json")
    rows,ratios = [],[]
    for group,tag in GROUPS.items():
        if group=="dialect":
            continue
        result = info["groups"][group]
        if not result["count"]:
            continue
        for phase in ("create","run"):
            values = result["median_of_medians_ns"][phase]
            comparison = result["ratios"][phase]
            keys = ("recovered-gcc","recovered-tcc","readable-gcc","readable-tcc")
            rows.append([tag,phase,result["count"],ms(values["direct"]),*[ms(values[m]) for m in keys]])
            ratios.append([tag,phase,*[ratio(comparison[m]) for m in keys]])
    return [
        "## Same opportunity to cache support code",
        f'The [separate control](cached/summary.json) used 20 balanced measured rounds on {info["programs"]} '
        f'program variants. It checked all {info["runs"]:,} measured application runs, plus '
        f'{info["warmups"]:,} warmups. Each compiler reused one object per ABI. Both external creation paths '
        "include process launch and reading the finished file. They begin with different prepared inputs, "
        "a compact typed plan or an application-specific C body and declarations. Neither includes inference "
        "or input preparation. Run times include the whole process. The two post hoc counted-loop examples are "
        "outside this fixed six-catalog control.",
        table(["Catalog","Phase (ms)","N","Direct","Labelled GCC","Labelled TinyCC","Structured GCC",
               "Structured TinyCC"],rows),
        "Lower than one favors the direct path. The same paired estimand uses matched blocks of four rounds "
        "and 2,000 resamples. This comparison can distinguish a build-time advantage from a runtime tradeoff.",
        table(["Catalog","Phase","Direct / labelled GCC","Direct / labelled TinyCC","Direct / structured GCC",
               "Direct / structured TinyCC"],ratios)]


def guests():
    kernels = read("portable/images.json")["kernels"]
    rows = []
    for folder in ("boots","boots-interactive","boots-repairs"):
        d = read("portable/"+folder+"/observations.json")
        for v,h in kernels.items():
            q = d[v]
            check(q["image"]==h,"different guest image")
            rows.append([f"[{folder}](portable/{folder}/observations.json)",q["release"],q["programs"],q["tests"],
                         number(q["bytes"])])
    return [
        "## Linux compatibility",
        "Each guest receives the writer, compact data, supervisor and test fixtures. Before starting an application "
        "the supervisor checks the generated file against the original digest. The counts are separate boots and "
        "repeated executions of existing tasks. They are unrelated to edits to a kernel. See the [batch](portable) "
        "and [additional](portable/EXTENDED.md) protocols.",
        table(["Log group","Linux","Programs","Checks","Reply bytes"],rows)]


def render():
    bundle = data(False)
    groups = [prompts(bundle["results"]),edits(),evidence(bundle["apps"]),costs(),control(),guests()]
    lines = ["# Recomputed evidence tables",
             "Generated by [scorecard.py](scorecard.py) from the committed observations. "
             "Read the [experiment guide](README.md) for the execution model, limitations and examples."]
    for group in groups:
        lines.extend(group)
    return ("\n\n".join(lines)+"\n").encode()


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create",action="store_true")
    args = cli.parse_args()
    output = render()
    record(TARGET,output,args.create)
    print(len(output),"bytes of results checked")
