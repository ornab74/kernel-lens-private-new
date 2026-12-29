"""New simulated histories for an additional paired comparison of fixed methods."""

from math import sqrt
from statistics import mean, stdev
from pathlib import Path
import sys
from ledger import load, uses, save_json, write_rows
from simulated_history import generate, segments, varied
from triage_order import Fitted


def run_one(repetition, demand):
    def data(block):
        return generate(block, demand, repeat=repetition)

    trained = Fitted(data("fit"))
    strength = trained.tune(data("validate"))
    pred = {
        cue: trained.forecast("example", cue, demand, strength).checks
        for cue in segments(demand)
    }
    base = {cue: varied(cue, demand) for cue in segments(demand)}
    volume = sorted(demand, key=lambda k: (-demand[k], k))[:5]
    # Lock the three ranked lists before inspecting later outcomes.
    for block in ["later", "shifted"]:
        ok = [x for x in data(block) if not x.wrong]
        risky = [x for x in ok if x.exceptions]
        m = sum(not x.exceptions.isdisjoint(pred[x.cue]) for x in risky)
        v = sum(not x.exceptions.isdisjoint(base[x.cue]) for x in risky)
        b = sum(not x.exceptions.isdisjoint(volume) for x in risky)
        yield dict(
            repeat=repetition,
            block=block,
            source_ok=len(ok),
            exceptions=len(risky),
            ranked=m,
            varied=v,
            busiest=b,
            ml_minus_varied_pp=round(100 * (m - v) / len(risky), 6),
        )


def summarize(rows):
    result = {}
    for b in ["later", "shifted"]:
        group = [x for x in rows if x["block"] == b]
        total = sum(x["exceptions"] for x in group)
        gap = [100 * (x["ranked"] - x["varied"]) / x["exceptions"] for x in group]
        avg = mean(gap)
        se = stdev(gap) / sqrt(len(gap))
        result[b] = dict(
            repetitions=len(group),
            families=2100 * len(group),
            local_ok=sum(x["source_ok"] for x in group),
            exceptions=total,
            model_wins=sum(n > 0 for n in gap),
            varied_wins=sum(n < 0 for n in gap),
            ties=gap.count(0),
            mean_gap_pp=round(avg, 5),
            monte_carlo_standard_error_pp=round(se, 5),
        )
        for method in ["ranked", "varied", "busiest"]:
            exposed = sum(x[method] for x in group)
            result[b][method + "_detected"] = exposed
            result[b][method + "_rate"] = round(exposed / total, 6)
            result[b][method + "_residual_rate"] = round(
                (total - exposed) / (result[b]["local_ok"] - exposed), 6
            )
    return result


def reproduce(path):
    path.mkdir(parents=True, exist_ok=False)
    demand = uses(load())
    rows = [v for j in range(1, 33) for v in run_one(j, demand)]
    out = summarize(rows)
    save_json(path / "summary.json", out)
    write_rows(path / "paired.csv", rows)
    return out


if __name__ == "__main__":
    print(reproduce(Path(sys.argv[1])))
