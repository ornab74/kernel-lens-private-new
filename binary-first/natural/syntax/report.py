"""Separate each first answer from a mechanical notation conversion."""
from argparse import ArgumentParser

from shared import check,record
from .select import HERE,read,decisions
from .evidence import NATIVE,FRESH,REBUILD
from .measure import SUMMARY


def render():
    proposed = decisions()
    scored = read(NATIVE)["answers"]
    fresh = read(FRESH)["results"]
    times = read(SUMMARY)["measurements"]
    check(times.keys()==fresh.keys()==read(REBUILD)["applications"].keys(),"timing and replication coverage")
    summary,detail,bench = [],[],[]
    for model in ("4b","9b"):
        for group in ("original","paraphrase","supplement"):
            keys = [k for k,v in proposed.items() if (v["model"],v["group"])==(model,group)]
            base = sum(scored[k]["baseline"] for k in keys)
            after = sum(scored[k]["solved"] for k in keys)
            work = [k for k in keys if scored[k]["selected"]=="TRANSLATED"]
            passed = sum(scored[k]["solved"] for k in work)
            check(base+passed==after,"a raw success changed")
            summary.append(f"| {model.upper()} | {group} | {len(keys)} | {base} | {len(work)} | {passed} | "
                           f"{len(work)-passed} | {after} |")
            for k in work:
                r,m = scored[k],proposed[k]
                link = "4b" if model=="4b" else model+"-"+m["panel"]
                detail.append(f'| [{k}]({link}-selection.json) | {r["passed"]}/{r["assigned"]} | '
                              f'{m["model_ns"]/1e9:.1f} | {m["reader_ns"]/1e6:.3f} | '
                              f'{", ".join(r["failures"][:3]) or "–"} |')
                if r["solved"]:
                    results = fresh[k].values()
                    total = sum(s["ok"]+s["failed"]+s["timeout"] for s in results)
                    passed_count = sum(s["ok"] for s in results)
                    fields = ("write_direct","recover","run_direct","run_gcc","run_tcc")
                    values = " | ".join(f'{times[k]["median_ns"][field]/1e6:.3f}' for field in fields)
                    bench.append(f'| [{k}](generated/{k}) | {4*r["assigned"]} | {passed_count:,}/{total:,} | {values} |')
    return "\n".join(["# What one notation pass changed","",
        "The [reader](accept.py) tries one conversion after a parser rejection. Every decision was saved "
        "before scoring. It used no tests to select a program. A new proposal can be syntactically valid "
        "and still wrong. A pass requires the complete assigned suite.","",
        "| Model | Panel | Requests | Raw pass | New proposals | New pass | New wrong | Total pass |",
        "|---|---|---:|---:|---:|---:|---:|---:|",*summary,"",
        "We designed these rules after inspecting initial 9B primary responses. Only the first response "
        "to each of the 28 requests is eligible. Four of them repeat tasks. The 4B experiment uses the same "
        "requests. Results overlap earlier [translations](../dialect), [edits](../repair) and later raw "
        "answers. They cannot be added together as distinct tasks or credited to the unassisted model.","",
        "## All newly accepted proposals","",
        "Each selection links to its full ledger. Reader time is a single wall-clock observation including "
        "the original rejection, conversion, emission and decoding. It can overlap model work on this host. "
        "Model time is the original first call.","",
        "| Proposal | Checks passed | Model (s) | Reader (ms) | First failed cases |","|---|---:|---:|---:|---|",
        *detail,"","## New programs that passed the assigned suite","",
        "The fresh runs use [the same additional corpus](../replication), including four rebuilds per ELF. "
        "Milliseconds are medians over 24 measured rounds. Write starts with the converted response. The last "
        "three columns measure a complete process, with the same input and the labelled C form for both compilers.","",
        "| Program | C checks | Fresh runs passed | Write | Recover | Native | GCC | TinyCC |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",*bench,""]).encode()


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create",action="store_true")
    args = cli.parse_args()
    record(HERE/"RESULTS.md",render(),args.create)
