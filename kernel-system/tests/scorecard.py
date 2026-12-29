#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the small offline report with every published panel, revision and paired table."""
import argparse
import json
from pathlib import Path
import re
import sys
from playwright.sync_api import sync_playwright

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from workload_weights import verify as verify_weights


def check(page_file,output,browser):
    text=page_file.read_text()
    data=json.loads(re.search(r'<script type="application/json" id="records">(.*?)</script>',text)[1])
    if output:
        output.mkdir(exist_ok=True,parents=True)
    failures=[]
    requests=[]
    with sync_playwright() as p:
        b=p.chromium.launch(executable_path=browser,headless=True,args=["--disable-dev-shm-usage"])
        page=b.new_page(viewport={"width":1330,"height":1070},accept_downloads=True,offline=True)
        page.set_default_timeout(60000)
        page.on("pageerror",lambda error:failures.append(str(error)))
        page.on("console",lambda message:failures.append(message.text) if message.type=="error" else None)
        def serve(route):
            requests.append(route.request.url)
            if requests!=["http://127.0.0.1/workloads"]:
                route.abort()
                return
            route.fulfill(status=200,content_type="text/html; charset=utf-8",body=text)
        page.route("**/*",serve)
        page.goto("http://127.0.0.1/workloads")
        page.wait_for_selector("#rows details")
        def layout(name):
            for w in (1330,810,390,320):
                page.set_viewport_size({"width":w,"height":1070})
                page.evaluate("window.scrollTo(0,0)")
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"),(name,w)
                assert not page.evaluate("""Array.from(document.querySelectorAll('.build,summary,.labels,#indicators'))
                    .filter(e=>e.clientWidth&&e.scrollWidth>e.clientWidth+1).length"""),(name,w)
                if output:
                    page.screenshot(path=output/f"{name}{w}.png")
            page.set_viewport_size({"width":1330,"height":1070})
        def mix(title):
            with page.expect_download() as event:
                page.click("#weight-save")
            doc=json.loads(event.value.path().read_text())
            checked=verify_weights(doc,data)
            if output:
                (output/(title+".json")).write_text(json.dumps(doc,indent=2)+"\n")
            return checked

        def mix_layout(name):
            for width in (1330,810,390,320):
                page.set_viewport_size({"width":width,"height":1030})
                page.locator("#weights").evaluate("e=>e.scrollIntoView()")
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"),(name,width)
                assert not page.evaluate("""Array.from(document.querySelectorAll('#weights summary,#weight-metrics,#weight-jobs,.weight-tools,.weight-group label,.weight-head,.weight-key'))
                    .filter(e=>e.clientWidth&&e.scrollWidth>e.clientWidth+1).length"""),(name,width)
                if output:
                    page.screenshot(path=output/f"{name}{width}.png")
            page.set_viewport_size({"width":1330,"height":1070})
        layout("start")
        tested=0
        for panel,items in data["panels"].items():
            page.click(f'[data-panel="{panel}"]')
            page.wait_for_selector(f'[data-panel="{panel}"][aria-pressed="true"]')
            for k,v in items.items():
                page.click(f'[data-build="{k}"]')
                page.wait_for_selector(f'[data-build="{k}"][aria-pressed="true"]')
                assert page.text_content("#subject")==v["title"]
                assert page.locator(".job").count()==v["size"]
                assert page.text_content("#ids").find(v["image"])>=0
                if 0<len(v["predicted"])<v["size"]:
                    page.check("#scored")
                    assert page.locator(".job").count()==len(v["predicted"])
                    page.uncheck("#scored")
                else:
                    assert page.is_disabled("#scored")
                for order in ["name","lowest","highest"]:
                    page.select_option("#order",order)
                    assert page.locator(".job").count()==v["size"]
                    if order=="name":
                        continue
                    val=[v["jobs"][n]["kernel"]["cost_pct"] for n in
                         page.locator(".job").evaluate_all("els=>els.map(e=>e.dataset.job)")]
                    assert val==sorted(val,reverse=order=="highest")
                page.fill("#query","there-is-no-such-workload")
                assert not page.locator(".job").count()
                page.fill("#query","")
                page.locator(".job summary").first.click()
                active=page.locator(".job[open]")
                record=v["jobs"][active.get_attribute("data-job")]
                assert active.locator("tbody tr").count()==v["pairs"]
                assert active.locator("tbody td").nth(1).inner_text()==format(record["kernel"]["before"][0],",")
                if panel=="standard" and (k=="tuned" or len(items)==1):
                    layout("table")
                with page.expect_download() as saved:
                    page.click("#export")
                val=json.loads(saved.value.path().read_text())
                assert val["comparison"]==v and val["measurements"]==data["measurements"]
                if "module" in v:
                    assert not page.locator("#weights").is_visible()
                else:
                    page.click("#weights summary")
                    assert page.locator("#weight-jobs input").count()>=v["size"]
                    selected=mix(panel+"-"+k)
                    assert selected["jobs"]==selected["units"]==v["size"]
                    assert selected["combinations"]==v["pairs"]
                    for field in ("kernel","total"):
                        assert abs(selected[field]["median"]-v["estimates"][field]["cost_pct"])<1e-7
                    if panel=="standard" and k=="broadopt":
                        page.click("#weight-all")
                        all_jobs=mix("all-49")
                        assert all_jobs["jobs"]==49 and all_jobs["combinations"]==7**4
                        mix_layout("all-jobs")
                        page.click("#weight-clear")
                        assert page.is_disabled("#weight-save")
                        page.fill('#weight-query',"pgbackup")
                        assert page.locator('#weight-jobs label:visible').count()==1
                        pg=page.locator('#weight-jobs input[data-code="pgbackup"]')
                        for rejected in ("-1","101","0.5",""):
                            pg.fill(rejected)
                            assert page.is_disabled("#weight-save")
                        pg.fill("2")
                        assert mix("two-backups")["units"]==2
                        page.fill('#weight-query',"redis")
                        page.locator('#weight-jobs input[data-code="redis"]').fill("10")
                        custom=mix("redis-and-backup")
                        assert custom["combinations"]==49 and custom["units"]==12
                        assert custom["jobs"]==2 and custom["scope"]=="cross-panel"
                        page.fill('#weight-query',"nonexistentjob")
                        assert page.locator("#weight-empty").is_visible()
                        assert mix("filtered")==custom
                        page.fill('#weight-query',"")
                        page.click("#weight-active")
                        assert page.locator("#weight-jobs label:visible").count()==2
                        assert mix("selected-only")==custom
                        mix_layout("weights")
                        page.click("#weight-panel")
                        assert mix("reset")==selected
                    page.click("#weights summary")
                tested+=1
            if panel=="zram":
                assert "Direct reads" in page.locator(".job[open]").inner_text()
                assert v["module"]["candidate"]["sha256"] in page.text_content("#ids")
                layout("zram")
            if panel=="mounted":
                assert "Original against original" in page.locator(".job[open]").inner_text()
                assert v["module"]["baseline"]["sha256"] in page.text_content("#ids")
                assert active.locator("tbody td").nth(7).inner_text()==format(record["control"]["kernel"]["after"][0],",")
                assert len(v["repeats"])==v["pairs"] and set(v["predicted"])==set(v["previous"])
                layout("mounted")
            if panel=="joint":
                assert "Four matched boots" in page.locator(".job[open]").inner_text()
                assert active.locator("tbody td").nth(7).inner_text()==format(record["contrasts"]["kernel"]["kernel"]["after"][0],",")
                assert active.locator("tbody td").nth(8).inner_text()==format(record["contrasts"]["driver"]["kernel"]["after"][0],",")
                assert len(v["trials"])==v["pairs"] and all(len(g)==4 for g in v["trials"])
                layout("joint")
            if panel=="postgres":
                layout("database")
        assert requests==["http://127.0.0.1/workloads"],requests
        assert not failures,failures[:4]
        b.close()
        print("Offline report checked",tested,"comparisons",len(data["panels"]),"panels, 4 viewports")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("page",type=Path)
    parser.add_argument("--screens",type=Path)
    parser.add_argument("--chromium",default="/usr/bin/chromium")
    a=parser.parse_args()
    check(a.page,a.screens,a.chromium)
