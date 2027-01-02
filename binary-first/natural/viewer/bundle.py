"""Assemble a self-contained offline record from saved plans, timing summaries and checked C."""
from argparse import ArgumentParser
import base64
import json
from pathlib import Path

from portable.catalog import examples, GROUPS
from portable.export import pack_plan
from live.examples import visible as sessions
from live.protocol import flatten
from live.requests import REQUESTS as INTERACTIVE
from program import SIG
from shared import ROOT, check, filehash, library, save, sha

HERE = ROOT/"viewer"
HTML = ROOT/"Proof.html"
NAMES = {
    "grayturn": ("Rotate a photograph","Media"),
    "transact": ("Transactional key-value store","Data tools"),
    "requests": ("HTTP status report","Linux & logs"),
    "routesum": ("Busiest web routes","Linux & logs"),
    "csvjson": ("CSV to JSON Lines","Data tools"),
    "footprint": ("Kernel footprint by directory","Linux & logs"),
    "bootgap": ("Longest gap in a boot log","Linux & logs"),
    "linediff": ("Line-by-line differences","Text"),
    "subtitles": ("Subtitle retimer","Media"),
    "symbols": ("Large Linux symbols","Linux & logs"),
    "queue": ("Worker pool scheduling","Algorithms"),
    "pages": ("LRU page cache","Linux & logs"),
    "words": ("Word frequencies","Text"),
    "ledger": ("Inventory reconciliation","Data tools"),
    "routes": ("Shortest paths","Algorithms"),
    "build": ("Dependency ordering","Algorithms"),
    "regions": ("Network components","Algorithms"),
    "ranges": ("Merge time intervals","Algorithms"),
    "window": ("Sliding-window maximum","Data tools"),
    "stack": ("Postfix calculator","Algorithms"),
    "distance": ("Edit distance","Text"),
    "life": ("One step of Life","Algorithms"),
    "runs": ("Byte run lengths","Data tools"),
    "blur": ("Grayscale smoothing","Media"),
    "bins": ("Stockroom inventory","Interactive"),
    "draft": ("Text editor with undo","Interactive"),
    "tickets": ("Support ticket queue","Interactive"),
    "meter": ("Workshop rate limiter","Interactive"),
    "canvas": ("Monochrome pixel editor","Interactive"),
    "median": ("Live median tracker","Interactive"),
    "calendar": ("Room reservations","Interactive"),
    "lexicon": ("Autocomplete index","Interactive"),
}


def b64(data):
    return base64.b64encode(data).decode("ascii")


def read(path):
    return json.loads((ROOT/path).read_bytes())


def numerical():
    support,abi = library()
    alt = (ROOT/"live/lib/service.bin").read_bytes()
    remote = read("live/lib/abi.json")
    model, live = read("intervals.json"),read("live/intervals.json")
    check(model.pop("abi")==filehash(ROOT/"lib/abi.json") and
          live.pop("abi")==filehash(ROOT/"live/lib/abi.json") and model==live,"different byte predictor")
    check(remote["sha256"]==sha(alt) and remote["bytes"]==len(alt),"wrong interactive service")
    return dict(service=b64(support),abi=abi,model=model,live=dict(abi=remote,service=b64(alt)),
                ops=[[op,SIG[op]] for op in sorted(SIG)])


def sources(path,shared,target):
    files = {}
    for key in ("readable","recovered"):
        f = path/(key+".c")
        before,marker,after = f.read_text().partition("/* Application lifted from SHA-256 ")
        check(marker and shared.setdefault(target,before+marker)==before+marker,"different C prelude")
        files[key] = dict(text=after,sha=filehash(f))
    return files


def solution(ex,group,stats,shared):
    manual = group=="assistant"
    track = "assistant" if manual else "autonomous" if ex.extra else (
        "paraphrase" if ex.name.endswith("-again") else "original")
    path = ex.folder
    typed = pack_plan(ex.plan)
    check(typed == (ROOT/"portable/plans"/group/(ex.name+".act")).read_bytes(), ex.name)
    cases = read("extra/cases.json" if ex.extra else "study/cases.json")[ex.target]
    c_files = sources(path,shared,"batch")
    if manual:
        answer = (ROOT/("extra/assisted/"+ex.name+".txt" if ex.extra else "study/assisted/"+ex.name+".ops")).read_text()
    else:
        folder = "extra" if ex.extra else "study"
        if ex.extra:
            final = read("extra/autonomous-native.json")["answers"][ex.name][-1]
        else:
            final = read("study/autonomous/native.json")["answers"][ex.name]["attempts"][-1]
        answer = read(f"{folder}/observations/{ex.name}-{final['step']}.json")["model"]["text"]
    sample = [[b64(x),b64(y[1])] for x,y in ex.examples()]
    return dict(key=group+"/"+ex.name, name=ex.name, target=ex.target, extra=ex.extra,
                source=track, prompt=(path/"request.txt").read_text().strip(), answer=answer,
                plan=b64(typed), plan_sha=sha(typed), sha=filehash(path/"app"), files=c_files, cases=len(cases),
                sample=sample, workload=cases["workload"], time=stats.get(track+"/"+ex.target))


def live_solutions(shared,demo):
    timings = {} if demo else read("live/timing-results.json")["measurements"]
    cases = read("live/cases.json")
    for track in (("assistant",) if demo else ("assistant","local")):
        answers = read("live/"+track+"-native.json")["answers"]
        for name,meta in read("live/"+track+"-portable.json")["applications"].items():
            path = ROOT/"live"/("examples" if track=="assistant" else "generated")/name
            plan = (ROOT/"live/plans"/track/(name+".liv")).read_bytes()
            source = "assistant" if track=="assistant" else "interactive"
            check(sha(plan)==meta["plan"] and filehash(path/"app")==meta["file"],"interactive program")
            samples = [[b64(x),b64(y)] for x,y in map(flatten,sessions(name))]
            yield dict(key="live/"+track+"/"+name,source=source,name=name,target=name,live=True,
                       prompt=INTERACTIVE[name],answer=read(path/"reply.json")["text"],
                       method=answers[name]["method"],cases=len(cases[name]),workload=cases[name]["workload"],
                       files=sources(path,shared,"live"),plan=b64(plan),plan_sha=sha(plan),sha=meta["file"],
                       sample=samples,time=timings.get(track+"/"+name))


def edited_solutions(shared):
    from extra.data import visible as followup
    from study.fixtures import visible
    times = read("repair/timing-results.json")["measurements"]
    decisions = read("repair/native.json")["requests"]
    for key,meta in read("repair/rebuild.json")["applications"].items():
        panel,target = meta["panel"],meta["target"]
        name = key.rsplit("-",1)[0]
        path = ROOT/"repair/generated"/key
        plan = (path/"plan.act").read_bytes()
        check(sha(plan)==meta["plan"] and filehash(path/"app")==meta["image"],"edited program")
        answer = read("repair/selected/"+key+".json")["text"]
        which = [k for k in ("early","late") if decisions[name][k]["program"]==key]
        check(which,"missing policy")
        examples = (followup if panel=="extra" else visible)(target)
        cases = read(panel+"/cases.json")[target]
        decision = decisions[name][which[0]]
        yield dict(key="search/"+key,source="search",name=key,target=target,extra=panel=="extra",original=name,
                   prompt=(path/"request.txt").read_text().strip(),answer=answer,policies=which,
                   cases=len(cases),workload=cases["workload"],model_ns=decision["model_ns"],
                   search_ns=decision["wall_ns"],calls=decision["calls"],files=sources(path,shared,"batch"),
                   plan=b64(plan),plan_sha=sha(plan),sha=meta["image"],sample=[[b64(x),b64(y[1])] for x,y in examples],
                   time=times["search/"+key])


def counted_solutions(shared):
    from study.fixtures import visible
    times = read("dialect/timing-results.json")["measurements"]
    proposals = read("dialect/selection.json")["answers"]
    for name,meta in read("dialect/rebuild.json")["applications"].items():
        path = ROOT/"dialect/generated"/name
        plan = (path/"plan.act").read_bytes()
        check(sha(plan)==meta["plan"] and filehash(path/"app")==meta["image"],"counted-loop program")
        cases = read("study/cases.json")[name]
        yield dict(key="dialect/"+name,source="dialect",name=name,target=name,original=name,
                   prompt=(path/"request.txt").read_text().strip(),answer=read(path/"reply.json")["text"],
                   cases=len(cases),workload=cases["workload"],model_ns=proposals[name]["language_ns"],
                   calls=1,files=sources(path,shared,"batch"),plan=b64(plan),plan_sha=sha(plan),
                   sha=meta["image"],sample=[[b64(x),b64(y[1])] for x,y in visible(name)],
                   time=times["dialect/"+name])


def decisions():
    rows = []
    policies = read("repair/native.json")["requests"]
    counted = read("dialect/native.json")["answers"]
    for extra in (False,True):
        group = "extra" if extra else "study"
        observations = read("extra/autonomous-native.json" if extra else "study/autonomous/native.json")["answers"]
        for name, data in observations.items():
            attempts = data if extra else data["attempts"]
            track = "autonomous" if extra else data["group"]
            target = name if extra else data["target"]
            responses = [read(f"{group}/observations/{name}-{s['step']}.json") for s in attempts]
            seen = []
            for a, step in zip(attempts,responses,strict=True):
                seen.append(dict(decision=a["visible"], solved=a["solved"], ns=a["model_ns"],
                                 answer=step["model"]["text"], passed=a.get("passed"), assigned=a.get("assigned"),
                                 message=step["outcome"].get("message"), failure=a.get("failure",{}).get("label")))
            rows.append(dict(name=name, track=track, target=target, request=responses[0]["model"]["request"],
                             attempts=seen,edits=policies.get(name),translation=counted.get(name)))
    for name,entry in read("live/local-native.json")["answers"].items():
        seen = []
        for i,step in enumerate(entry["raw"],1):
            row = read(f"live/observations/{name}-{i}.json")
            raw = row["selection"]["raw"]
            seen.append(dict(decision=raw["status"],solved=step["solved"],ns=row["model"]["elapsed_ns"],
                             answer=row["model"]["text"],passed=step["passed"],assigned=step["assigned"],
                             message=raw.get("message"),failure=next(iter(step.get("failures",[])),None)))
        selected = entry["selected"]
        rows.append(dict(name=name,track="interactive",target=name,request=INTERACTIVE[name],attempts=seen,
                         selected=dict(method=entry["method"],solved=selected["solved"],passed=selected["passed"],
                                       assigned=selected["assigned"])))
    check(len(rows)==42,"model request coverage")
    return rows


def data(demo):
    model, shared, records = numerical(), {}, []
    for group in (("assistant",) if demo else GROUPS):
        for ex in examples(group):
            scores = {} if demo else read(("extra" if ex.extra else "study")+"/timing-results.json")["measurements"]
            records.append(solution(ex,group,scores,shared))
    records.extend(live_solutions(shared,demo))
    if not demo:
        records.extend(edited_solutions(shared))
        records.extend(counted_solutions(shared))
        check(all(r["time"] for r in records),"missing measurements")
    check({q["target"] for q in records}==set(NAMES) and len({q["key"] for q in records})==len(records),
          "coverage of successful examples")
    priority = {"assistant":4, "dialect":3, "search":2, "paraphrase":1}
    records.sort(key=lambda a:(list(NAMES).index(a["target"]),priority.get(a["source"],0)))
    return dict(spec=model, cPrefix=shared, apps=records, titles=NAMES, demo=demo,
                results=[] if demo else decisions())


def render(payload):
    body = (HERE/"page.html").read_text()
    assets = ("style.css","writer.js","simulate.js","display.js")
    for file in assets:
        marker = "@@"+file+"@@"
        check(body.count(marker)==1, "asset marker "+file)
        body = body.replace(marker,(HERE/file).read_text())
    data = json.dumps(payload,ensure_ascii=True,separators=(",",":")).replace("<",r"\u003c")
    check(body.count("@@data@@")==1, "data tag")
    return body.replace("@@data@@",data).encode("utf-8")


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--demo",action="store_true",help="assistant-only development view")
    cli.add_argument("--json",action="store_true",help="emit just the packed data to a separate file")
    cli.add_argument("--output",type=Path,default=HTML)
    cli.add_argument("--create",action="store_true")
    args = cli.parse_args()
    check(args.output!=HTML or not (args.demo or args.json), "choose a separate development path")
    payload = data(args.demo)
    raw = json.dumps(payload,separators=(",",":")).encode() if args.json else render(payload)
    if args.create and not args.output.exists():
        save(args.output,raw)
    check(args.output.read_bytes()==raw,"viewer build differs")
    print(len(payload["apps"]), "verified programs",len(raw),"bytes",sha(raw))


if __name__ == "__main__":
    main()
