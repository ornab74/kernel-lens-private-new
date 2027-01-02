"""Lock every applicable first-answer decision using only the saved response text."""
from argparse import ArgumentParser
from time import perf_counter_ns

from paired.collect import BASE,OBS,read,requests,validate
from shared import check,encode,filehash,record
from .accept import inspect

HERE = BASE/"syntax"
PLAN = HERE/"schedule.json"
GROUPS = ("9b-study","9b-extra","4b")
DEPENDENCIES = """syntax/PLAN.md syntax/select.py syntax/accept.py syntax/evidence.py syntax/measure.py
syntax/report.py syntax/__main__.py paired/schedule.json paired/collect.py paired/score.py
study/schedule.json study/timing-plan.json extra/schedule.json replication/registry.json
replication/examine.py repair/notation.py dialect/translate.py direct.py reader.py check.py
blocks.py program.py shared.py roundtrip.py cohort.py""".split()


def freeze(create=False):
    names = [(name,panel,group,target) for name,panel,group,target,*_ in requests()
             if group not in ("negative","interactive")]
    check(len(names)==28,"different panel")
    evidence = dict(groups=GROUPS,requests=names,files={s:filehash(BASE/s) for s in DEPENDENCIES})
    record(PLAN,encode(evidence),create)
    return filehash(PLAN)


def candidates(group):
    small = group=="4b"
    for name,panel,subset,target,text,_ in requests():
        if subset in ("negative","interactive") or not (small or group=="9b-"+panel):
            continue
        path = OBS/(name+".json") if small else BASE/panel/"observations"/(name+"-1.json")
        receipt = read(path.parent/"collection.json")
        check(filehash(path)==receipt["records"][path.name],"unexpected transcript")
        row = read(path)
        check(row["name"]==name and (small or row["index"]==1),"answer order")
        validate(row["model"],panel,text,small)
        yield group[:2]+"-"+name,dict(name=name,model=group[:2],panel=panel,target=target,
                                       group=subset,transcript=filehash(path)),row["model"]


def select(group,create=False):
    path = HERE/(group+"-selection.json")
    previous = read(path)["decisions"] if path.exists() else {}
    table = {}
    for key,tags,model in candidates(group):
        begin = perf_counter_ns()
        verdict,_ = inspect(model["text"])
        ns = perf_counter_ns()-begin
        elapsed = previous[key]["reader_ns"] if key in previous else ns
        check(type(elapsed) is int and elapsed>0,"reader time")
        table[key] = dict(tags,result=verdict,reader_ns=elapsed,model_ns=model["elapsed_ns"])
    check(len(table)=={"9b-study":20,"9b-extra":8,"4b":28}[group],"incorrect coverage")
    record(path,encode(dict(protocol=freeze(),decisions=table)),create)
    print(group,len(table),"answers",sum(q["result"]["decision"]=="TRANSLATED" for q in table.values()),
          "additional proposals")
    return table


def decisions():
    result = {k:v for group in GROUPS for k,v in select(group).items()}
    check(len(result)==56,"unique application requests per configuration")
    return result


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("group",choices=GROUPS+("register","check","all"))
    cli.add_argument("--create",action="store_true")
    args = cli.parse_args()
    if args.group=="all":
        decisions()
    elif args.group in GROUPS:
        select(args.group,args.create)
    else:
        print(freeze(args.group=="register"))
