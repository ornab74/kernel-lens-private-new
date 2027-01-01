"""Optional offline browser replay, including every named job and missed-increase count."""

from collections import Counter
from shutil import which

from .view import HERE, dataset, render, require


def expected(data):
    """Count directly from the per-cycle arrays and keep the full-precision values."""
    result = []
    for version, study in data.items():
        for panel, chart in study["panels"].items():
            for method in chart["mae"]:
                for limit in (0,0.25,0.5,1,2,5):
                    counts = Counter()
                    largest = None
                    for dot in chart["dots"]:
                        for cycle,values in zip(dot["cycles"],dot["jobRuns"],strict=True):
                            for v,p in zip(values,dot["byJob"][method],strict=True):
                                counts[v>limit,p>limit] += 1
                                if v > limit >= p and (largest is None or v > largest[0]):
                                    largest = v,dot["id"],str(cycle)
                    require(counts.total() == chart["n"]*len(chart["jobs"]), "lost a measurement")
                    result.append([version,panel,method,str(limit),counts[True,False],
                                   counts[True,True],counts[False,True],
                                   list(largest[1:]) if largest else None])
    return result


SCRIPT = r"""
() => {
    const by = name => document.getElementById(name);
    const change = (name,value) => {
        const x = by(name);
        x.value = value;
        if (x.value !== value) throw Error("Missing choice "+name+" "+value);
        x.dispatchEvent(new Event("change"));
    };
    const check = (ok,why) => {if (!ok) throw Error(why)};
    const report = JSON.parse(by("payload").textContent);
    const result = [];
    let pairs=0,observations=0,panels=0,models=0;
    for (const [v, study] of Object.entries(report.data)) {
        change("release",v);
        for (const [p, chart] of Object.entries(study.panels)) {
            change("panel",p);
            panels++;
            for (const m of Object.keys(chart.mae)) {
                change("method",m);
                for (const loss of ["mae","jobMAE"]) {
                    change("loss",loss);
                    models++;
                    check(by("mae").textContent===chart[loss][m].toFixed(4)+" pp","MAE");
                    check(by("explain").textContent.length>5,"missing method description");
                }
                const stage=study.update && ["updated","copied"].includes(m);
                check(by("lock").textContent===(stage?study.update:study.lock),"wrong lock");
                for (const t of ["0","0.25","0.5","1","2","5"]) {
                    change("threshold",t);
                    const counts=["misses","hits","alarms"].map(k=>Number(by(k).textContent));
                    let where=null;
                    if (!by("miss").hidden) {
                        by("inspect").click();
                        where=[by("build").value,by("cycle").value];
                        check(by("jobs").querySelector(".missed")!==null,"missing row highlight");
                    }
                    result.push([v,p,m,t,...counts,where]);
                }
            }
            change("method",study.method);
            change("threshold","0.5");
            for (const cell of chart.dots) {
                change("build",cell.id);
                check(by("cycle").value==="mean","stale cycle");
                check(by("cycles").rows.length===cell.runs.length,"cycles");
                for (let i=0;i<cell.jobRuns.length;i++) {
                    change("cycle",String(cell.cycles[i]));
                    pairs++;
                    const actual=Object.fromEntries(Array.from(by("jobs").rows,r=>
                        [r.cells[0].textContent,parseFloat(r.cells[2].textContent)]));
                    for (let j=0;j<chart.jobs.length;j++) {
                        const name=report.titles[chart.jobs[j]];
                        check(Math.abs(actual[name]-cell.jobRuns[i][j])<=0.000501,"job "+name);
                        observations++;
                    }
                }
                if (study.method==="transfer") {
                    for (const [i,job] of chart.jobs.entries()) {
                        change("channeljob",job);
                        const parts=Array.from(by("contributions").rows,r=>parseFloat(r.cells[2].textContent));
                        check(Math.abs(parts.reduce((x,y)=>x+y,0)-cell.byJob[study.method][i])<0.00001,
                              "contribution totals");
                    }
                }
            }
        }
    }
    return {result,pairs,observations,panels,models};
}
"""


def run():
    from playwright.sync_api import sync_playwright
    doc = dataset()
    path = HERE/"Workload-Evidence.html"
    require(path.read_bytes() == render(doc), "unverified page")
    wanted = expected(doc["data"])
    errors = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=which("chromium"))
        page = browser.new_page(offline=True,viewport={"width":1280,"height":910})
        page.on("pageerror",lambda e: errors.append(str(e)))
        page.on("request",lambda e: errors.append(e.url))
        page.set_content(path.read_text())
        page.wait_for_selector("#jobs tr")
        got = page.evaluate(SCRIPT)
        require(got.pop("result") == wanted, "wrong count or selected miss")
        require(got == dict(pairs=902,observations=20122,panels=22,models=390), "incomplete view")
        for width in (1280,960,840,800,768,390,320):
            page.set_viewport_size({"width":width,"height":900})
            for version in doc["data"]:
                page.select_option("#release",version)
                require(page.evaluate("document.documentElement.scrollWidth") == width,
                        f"overflow at {width} pixels for {version}")
        browser.close()
    require(not errors,str(errors))
    print("Verified",got,"and",len(wanted),"threshold selections with no page errors or requests")


if __name__ == "__main__":
    run()
