"""Build the offline research report from the published tables."""

import argparse
import base64
from collections import defaultdict
import json
from pathlib import Path
from shutil import which
from statistics import mean
from string import Template


HERE = Path(__file__).resolve().parent
PROOF = HERE.parent / "binary-first"
FIELD = HERE.parent / "hyperscale"


def read(path):
    return json.loads(path.read_bytes())


def collect():
    brain = read(PROOF / "lab/results/brain.json")
    exact = read(PROOF / "lab/results/join.json")["groups"]["held"]
    single = read(PROOF / "words/speed.json")
    batch = read(PROOF / "batch/speed.json")
    checks = read(PROOF / "check/speed.json")
    if (brain["different"] or exact["form"] != "arithmetic"
            or exact["programs"] != brain["tested"]
            or sum(brain["native"].values()) != brain["tested"]):
        raise ValueError("recheck writer coverage")
    models = read(FIELD / "decisions/results/synthesis.json")["studies"]
    images = {}
    pairs = []
    for study, score in models.items():
        folder = FIELD / study / "evidence"
        if not score["misses"]:
            raise ValueError("review the study status")
        for path in (folder / "builds").glob("*/*.json"):
            record = read(path)
            images[record["binary"]["image"]] = path.parent.name
        pairs.extend(read(folder / "pairs.json"))
    jobs = sum(len(r.get("job_pct", r.get("observed_jobs_pct"))) for r in pairs)
    later = models["crossseries"]["mae_pp"]
    target = FIELD / "workloads/evidence"
    forecasts = read(target / "forecasts.json")["forecasts"]
    workflow = read(target / "results.json")
    records = read(target / "pairs.json")
    groups = defaultdict(list)
    for r in records:
        for name, value in r["job_pct"].items():
            groups[r["build"], name].append(value)
    estimates = [forecasts[b]["job_pct"]["transfer"][key] for b, key in groups]
    missed = sum(y > .5 for cell in groups.values() for y in cell)
    if (not missed or max(estimates) >= 0 or workflow["production_authorized"]
            or len(groups) != 96 or any(len(v) != 5 or mean(v) > .5 for v in groups.values())
            or workflow["primary"]["field"] != workflow["primary"]["transfer"]
            or len(images) != 147 or len(models) != 5):
        raise ValueError("review the scope and job misses")
    times = {n: [row["methods"][m]["median_total_ms"]
                 for m in ("python", "native", "live")]
             for n, row in checks["widths"].items()}
    selections = {"all": workflow["primary"], **workflow["modes"]}
    losses = {k: [scores[m]["mae_pp"] for m in ("zero", "historical", "transfer")]
              for k, scores in selections.items()}
    graph = json.dumps(dict(times=times, losses=losses), separators=(",", ":"), allow_nan=False)
    return dict(
        screenshot=base64.b64encode((PROOF / "hello-proof.png").read_bytes()).decode(),
        date="1 January 2027", graph=graph,
        hello=(PROOF / "lab/hello-proof-native").stat().st_size,
        example=(PROOF / "words/example-filter").stat().st_size,
        produced=f'{brain["native"]["executed"]:,}', refused=f'{brain["native"]["refused"]:,}',
        tested=f'{brain["tested"]:,}', coverage=f'{brain["native"]["executed"]/brain["tested"]:.1%}',
        single_ratio=f'{single["paired"]["total"]["median_ratio"]:.2f}',
        single_ms=f'{single["times"]["words"]["total_ms"]["median"]:.2f}',
        tiny_ms=f'{single["times"]["tiny"]["total_ms"]["median"]:.2f}',
        prompts=single["tasks"], batch_ratio=f'{batch["primary"]["create_ns"]["ratio"]:.2f}',
        live_ratio=f'{batch["primary"]["through_ns"]["ratio"]:.2f}',
        check_ratio=f'{checks["widths"]["256"]["median_paired_ratio"]:.2f}',
        checked=f'{checks["filters_checked"]:,}', runs=f'{checks["executions"]:,}',
        images=len(images), releases=len(set(images.values())), observations=f'{jobs:,}',
        pairs=len(pairs), gain=f'{1-later["updated"]/later["cold"]:.1%}',
        initial=f'{later["cold"]:.4f}', updated=f'{later["updated"]:.4f}',
        zero_gain=f'{workflow["gains"]["zero"]["gain_percent"]:.1f}%',
        missed=missed, population=workflow["primary"]["transfer"]["n"],
        github="https://github.com/ornab74/kernel-lens-private-new/blob/main",
    )


def browser_check(report, values):
    """Exercise the saved file without loading any external pages."""
    from playwright.sync_api import sync_playwright

    graph = json.loads(values["graph"])
    errors = []
    count = 0
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=which("chromium"))
        page = browser.new_page(offline=True)
        page.on("request", lambda r: errors.append(r.url))
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.set_content(report.decode())
        page.wait_for_selector("#losses .row")
        if not page.locator("img").evaluate("im => im.complete && im.naturalWidth > 0"):
            raise ValueError("missing desktop image")
        base = values["github"] + "/"
        for url in page.locator("a").evaluate_all("links => links.map(a => a.href)"):
            if not url.startswith(base) or not (HERE.parent / url[len(base):]).is_file():
                raise ValueError("missing evidence link " + url)
        for width in (1480, 1280, 1080, 940, 830, 821, 820, 780, 600, 581, 580, 512, 390, 350, 320):
            page.set_viewport_size(dict(width=width, height=1000))
            for size, times in graph["times"].items():
                page.select_option("#width", size)
                if (page.locator("#times b").all_text_contents() != [f"{x:.3f} ms" for x in times[:2]]
                        or f"{times[2]:.3f}" not in page.locator("#live").inner_text()):
                    raise ValueError("wrong timing")
                for key, errors_pp in graph["losses"].items():
                    page.select_option("#mode", key)
                    if (page.locator("#losses b").all_text_contents() != [f"{x:.4f} pp" for x in errors_pp]
                            or f"{errors_pp[1]-errors_pp[2]:.4f}" not in page.locator("#difference").inner_text()):
                        raise ValueError("wrong forecast error")
                    if (page.evaluate("document.documentElement.scrollWidth") != width
                            or not page.evaluate("""[...document.querySelectorAll('.bar')].every(
                                el => el.offsetWidth > 0 && el.offsetWidth <= el.parentNode.offsetWidth)""")):
                        raise ValueError(f"layout overflow at {width}")
                    count += 1
        browser.close()
    if errors:
        raise ValueError(str(errors))
    print("Verified", count, "views with no browser errors or external requests")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--browser", action="store_true")
    args = parser.parse_args()
    path = HERE / "Progress.html"
    values = collect()
    report = Template((HERE / "progress.html.in").read_text()).substitute(values).encode()
    if not args.verify:
        path.write_bytes(report)
    if path.read_bytes() != report:
        raise ValueError("different progress report")
    print("Verified", path.name, len(report), "bytes")
    if args.browser:
        browser_check(report, values)


if __name__ == "__main__":
    main()
