"""Assemble a self-contained offline record from saved plans, timing summaries and checked C."""
from argparse import ArgumentParser
import base64
import json
from pathlib import Path

from portable.catalog import examples, GROUPS
from portable.export import pack_plan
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
}


def b64(data):
    return base64.b64encode(data).decode("ascii")


def read(path):
    return json.loads((ROOT/path).read_bytes())


def numerical():
    support,abi = library()
    return dict(service=b64(support),abi=abi,model=read("intervals.json"),
                ops=[[op,SIG[op]] for op in sorted(SIG)])


def solution(ex,group,stats,shared):
    manual = group=="assistant"
    track = "assistant" if manual else "autonomous" if ex.extra else (
        "paraphrase" if ex.name.endswith("-again") else "original")
    path = ex.folder
    typed = pack_plan(ex.plan)
    check(typed == (ROOT/"portable/plans"/group/(ex.name+".act")).read_bytes(), ex.name)
    cases = read("extra/cases.json" if ex.extra else "study/cases.json")[ex.target]
    c_files = {}
    for key in ("readable","recovered"):
        f = path/(key+".c")
        before,marker,after = f.read_text().partition("/* Application lifted from SHA-256 ")
        check(marker and shared.setdefault("prefix",before+marker)==before+marker, "different C prelude")
        c_files[key] = dict(text=after,sha=filehash(f))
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
                plan=b64(typed), sha=filehash(path/"app"), files=c_files, cases=len(cases),
                sample=sample, workload=cases["workload"], time=stats.get(track+"/"+ex.target))


def decisions():
    rows = []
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
                             attempts=seen))
    return rows


def data(demo):
    model, shared, records = numerical(), {}, []
    for group in (("assistant",) if demo else GROUPS):
        for ex in examples(group):
            scores = {} if demo else read(("extra" if ex.extra else "study")+"/timing-results.json")["measurements"]
            records.append(solution(ex,group,scores,shared))
    check({q["target"] for q in records}==set(NAMES),"coverage of successful examples")
    records.sort(key=lambda a:(list(NAMES).index(a["target"]), a["source"]=="assistant", a["source"]=="paraphrase"))
    return dict(spec=model, cPrefix=shared["prefix"], apps=records, titles=NAMES, demo=demo,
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
