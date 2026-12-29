#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Check one local HTML document in Chromium and reject all outside requests."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import argparse
import re
import os
import sys
import json
import hashlib
from http.server import BaseHTTPRequestHandler,HTTPServer
from threading import Thread
from contextlib import contextmanager
import shutil


@contextmanager
def local_file(path):
    # Stream large viewers once over loopback. Intercepting a 100+ MB response
    # through the debug protocol can exceed the browser's message-size ceiling.
    class OneFile(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path!="/":
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type","text/html; charset=utf-8")
            self.send_header("Content-Length",str(path.stat().st_size))
            self.send_header("Cache-Control","no-store")
            self.end_headers()
            with path.open("rb") as fh:
                shutil.copyfileobj(fh,self.wfile,length=512*1024)
        def log_message(self,*args):
            pass
    with HTTPServer(("127.0.0.1",0),OneFile) as srv:
        thread=Thread(target=srv.serve_forever,daemon=True)
        thread.start()
        try:
            yield "http://127.0.0.1:"+str(srv.server_port)+"/"
        finally:
            srv.shutdown()
            thread.join()

ROOT=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser()
p.add_argument("html",type=Path,nargs="?",default=ROOT/"Kernel-Lens-Systems.html")
p.add_argument("--screens",type=Path)
p.add_argument("--archive",type=Path,default=ROOT/"linux-6.12.123.tar.gz")
p.add_argument("--chromium",default="/usr/bin/chromium")
p.add_argument("--file-origin",action="store_true",help="verify opening the local file in browsers that allow file URLs")
opts=p.parse_args()
if opts.screens:
    opts.screens.mkdir(exist_ok=True,parents=True)
errors, requests, views=[],[],[]
with sync_playwright() as play:
    b=play.chromium.launch(executable_path=opts.chromium,headless=True,args=["--disable-dev-shm-usage"])
    page=b.new_page(viewport={"width":1440,"height":1000},accept_downloads=True,offline=True)
    page.set_default_timeout(100000)
    page.on("pageerror",lambda err:errors.append(str(err)))
    page.on("request",lambda req:requests.append(req.url))
    page.on("console",lambda msg: errors.append(msg.text[:250]) if msg.type=="error" else None)
    source=opts.html.resolve().as_uri()
    if opts.file_origin:
        page.goto(source,timeout=480000)
    else:
        with local_file(opts.html.resolve()) as source:
            page.route("**/*",lambda r:r.continue_() if r.request.url==source else r.abort())
            page.context.set_offline(False)
            page.goto(source,timeout=480000)
            page.context.set_offline(True)
    page.wait_for_selector("#main:not([hidden])",timeout=480000)
    builds=page.locator("#build option").evaluate_all("options=>options.map(o=>o.value)")
    default=page.input_value("#build")
    print("opened",len(builds),"revisions, default",default,flush=True)
    def tab(name):page.click('nav [data-tab="'+name+'"]')
    def choose(key):
        page.select_option("#build",key)
        assert page.input_value("#build")==key
    def ask(question,need=None):
        page.fill("#ask",question);page.press("#ask","Enter")
        page.wait_for_selector("#response:not([hidden])")
        value=page.inner_text("#response")
        if need and need not in value: raise AssertionError((question,need,value[:500]))
        return value
    def photo(section,w):
        full=page.evaluate("document.documentElement.scrollWidth")
        assert full<=w+1,(section,full,w,page.evaluate(
            "[...document.querySelectorAll('body *')].filter(el=>el.getBoundingClientRect().right>innerWidth+3&&el.clientWidth>50).slice(0,6).map(x=>[x.tagName,x.className])"))
        views.append([section,w,full])
        if opts.screens:
            page.screenshot(path=opts.screens/(section+str(w)+".png"))
    def identify(path,need):
        page.set_input_files("#binary",path)
        page.wait_for_function("s=>!document.getElementById('identify').disabled && document.getElementById('alert').textContent.includes(s)",arg=need)
    def saved():
        with page.expect_download() as event:
            page.click("#download")
        return Path(event.value.path()).read_bytes()
    for w,h in [(1440,1000),(820,940),(390,870),(350,780)]:
        page.set_viewport_size({"width":w,"height":h})
        tab("overview");photo("overview",w)
        clipped=page.locator("#build").evaluate("""s=>{
            const c=document.createElement('canvas').getContext('2d'),style=getComputedStyle(s);
            c.font=style.fontWeight+' '+style.fontSize+' '+style.fontFamily;
            return [...s.options].filter(o=>c.measureText(o.text).width+36>s.clientWidth).map(o=>o.value);
        }""")
        assert not clipped,(w,clipped)
        if w==1440 and page.locator('.chips [data-ask^="Line history for"]').count():
            page.locator('.chips [data-ask^="Line history for"]').click()
            page.wait_for_selector("#response:not([hidden])")
            assert "exact entries" in page.inner_text("#response")
            choose("base")
            choose(default)
        tab("apps");photo("apps",w)
        if (ROOT/"results/comparisons.json").exists():
            tab("compare")
            page.select_option("#cohort","standard")
            page.select_option("#pairjob","all")
            page.select_option("#pairmetric","kernel")
            page.locator("[data-pair=stack]").click()
            assert page.locator("#paircounts tbody tr").count()==9
            photo("compare",w)
            page.select_option("#pairmetric","total")
            page.select_option("#pairjob","redis")
            with page.expect_download() as event:
                page.locator("[data-savepair]").click()
            copy=json.loads(Path(event.value.path()).read_text())
            assert (copy["panel"],copy["build"],copy["job"],copy["metric"])==("standard","stack","redis","total")
            assert len(copy["effect"]["runs"])==9 and len(copy["after"])==9
            page.select_option("#cohort","applications")
            assert page.locator("#pairjob").input_value()=="all"
            assert page.locator("#paircounts tbody tr").count()==7
        tab("workloads");page.wait_for_selector("#group")
        assert page.locator("tbody tr").count()==35
        page.select_option("#group","holdout")
        assert page.locator("tbody tr").count()==10
        page.locator('#view [data-job="collector"]').click()
        assert "Combined metrics scrape" in page.inner_text("#job-detail")
        page.select_option("#sort","loss");photo("workloads",w)
        page.select_option("#group","all")
        tab("learning");photo("learning",w)
        if page.locator('#view [data-ask^="Path history for"]').count():
            page.locator('#view [data-ask^="Path history for"]').first.click()
            assert page.locator(".path-run [data-state]").count()==len(builds)
            assert "earlier builds only" in page.inner_text("#response")
            page.locator(".path-step details summary").first.click()
            photo("history",w)
            page.click("#dismiss")
        if page.locator("[data-evidence]").count():
            assert page.locator("[data-evidence]").count()==10
            page.locator("[data-evidence]").first.click()
            if page.locator("#weights [data-job]").count():
                page.locator("#weights [data-job]").first.click()
                assert page.is_visible("#job-detail")
        tab("source");page.wait_for_selector("#spot");photo("source",w)
    page.set_viewport_size({"width":1440,"height":1000})
    choose("mib")
    page.wait_for_selector("#spot")
    page.fill('#symbol','netstat_seq_show');page.press('#symbol','Enter')
    page.wait_for_function("()=>document.querySelector('#spot')?.textContent.includes('netstat_seq_show') || document.querySelector('.source-title')?.textContent.includes('net/ipv4/proc.c · 484')")
    assert saved()==(ROOT/"builds/mib/source/net/ipv4/proc.c").read_bytes()
    page.fill("#jump-line","15");page.press("#jump-line","Enter")
    page.wait_for_function("()=>document.querySelector('#spot .n')?.innerText==='15'")
    page.click("#view [data-toggle]")
    assert saved()==(ROOT/"patches/mib.patch").read_bytes()
    page.click('#view [data-toggle]')
    ask("Where is start_kernel?","init/main.c")
    page.locator("#response [data-open-current]").click()
    page.wait_for_function("()=>document.querySelector('.source-title')?.innerText.includes('init/main.c')")
    ask("Which workloads called netstat_seq_show?","calls")
    ask("Does Redis call it?","no resolved calls")
    ask("Compare it across builds","debug information")
    ask("Which tests first?","First tests")
    ask("net/ipv4/proc.c:484","net/ipv4/proc.c")
    page.click("#response [data-open-current]")
    page.wait_for_function("()=>document.querySelector('#spot .n')?.innerText==='484'")
    page.click("#response summary")
    with page.expect_download() as chat:
        page.click('#response [data-conversation="save"]')
    answers=json.loads(Path(chat.value.path()).read_bytes())["questions"]
    assert answers[-1]["answer"]["line"]==484 and answers[-1]["answer"]["build"]=="mib"
    page.click('#response [data-revisit="'+str(len(answers)-2)+'"]')
    assert "First tests" in page.inner_text("#response")
    page.click("#response summary")
    page.click('#response [data-conversation="clear"]')
    assert page.is_hidden("#response")
    ask("What got slower?","higher counts")
    ask("What did the model miss?","Learning history")
    ask("Show binary changes","compiled kernel")
    ask("Why did it miss the collector?","Absolute error")
    ask("where is definitely_missing_entry_86420","No measured answer")
    page.click("#dismiss")
    tab("overview")
    identify(ROOT/"builds/base/bzImage","Verified bzImage")
    assert page.input_value("#build")=="base"
    bad=bytearray((ROOT/"builds/base/bzImage").read_bytes())
    bad[len(bad)//2]^=1
    identify({"name":"modified.bzImage","mimeType":"application/octet-stream","buffer":bytes(bad)},
             "Unknown binary")
    assert page.input_value("#build")=="base"
    modules=json.loads((ROOT/"builds/base/build.json").read_text())["modules"]
    matches=json.loads((ROOT/"builds/mib/build.json").read_text())["modules"]
    name="net/ipv4/netfilter/iptable_nat.ko"
    assert modules[name]["sha256"]==matches[name]["sha256"]
    identify(ROOT/"builds/base/modules"/name,"shared by")
    assert page.locator("#response [data-reply]").count()>=2
    assert "Next file to check" in page.inner_text("#response")
    page.click("[data-sharedfiles]")
    assert page.input_value("#build")=="base"
    page.fill(".shared-files input","__no_such_path__")
    assert not page.locator("[data-savecommon]").count()
    page.fill(".shared-files input","iptable_nat.c")
    with page.expect_download() as proof:
        page.click("[data-saveproof]")
    listing=json.loads(Path(proof.value.path()).read_text())
    assert listing["status"]=="shared" and {"base","stack"}<=set(listing["candidates"])
    assert listing["hashes"]==[modules[name]["sha256"]]
    record=next(f for f in listing["files"] if f["path"]=="net/ipv4/netfilter/iptable_nat.c")
    with page.expect_download() as src:
        page.click("[data-savecommon]")
    assert hashlib.sha256(Path(src.value.path()).read_bytes()).hexdigest()==record["sha256"]
    assert page.input_value("#build")=="base"
    prior_width=page.viewport_size
    for width in [1340,370]:
        page.set_viewport_size({"width":width,"height":910})
        page.locator(".shared-files").scroll_into_view_if_needed()
        photo("shared-files",width)
    page.set_viewport_size(prior_width)
    page.click("[data-sharedfiles]")
    with page.expect_file_chooser() as picker:
        page.locator("[data-companion]").click()
    picker.value.set_files(ROOT/"builds/mib/bzImage")
    page.wait_for_function("()=>document.getElementById('alert').textContent.includes('Verified 2 files')")
    assert page.input_value("#build")=="mib"
    tab("source")
    page.click("#binary-pair summary")
    assert page.locator("#compare-files").is_disabled()
    page.set_input_files("#before-files",ROOT/"builds/base/bzImage")
    page.set_input_files("#after-files",ROOT/"builds/stack/bzImage")
    page.click("#compare-files")
    page.wait_for_selector("[data-exportpair]")
    assert "3 changed" in page.inner_text("#paired-versions")
    with page.expect_download() as event:
        page.click("[data-exportpair]")
    pair=json.loads(Path(event.value.path()).read_text())
    assert pair["before"]["candidates"]==["base"] and pair["after"]["candidates"]==["stack"]
    assert len(pair["changed"])==3 and pair["identical"]>3000
    assert set(f["path"] for f in pair["changed"])=={"fs/seq_file.c","fs/proc/task_mmu.c","net/ipv4/proc.c"}
    assert any(r["panel"]=="standard" and r["kernelCostPct"]<0 for r in pair["panels"])
    j=next(i for i,r in enumerate(pair["changed"]) if r["path"]=="fs/seq_file.c")
    for side in ("before","after"):
        with page.expect_download() as saved_pair:
            page.click(f'[data-pair{side}="{j}"]')
        buf=Path(saved_pair.value.path()).read_bytes()
        assert hashlib.sha256(buf).hexdigest()==pair["changed"][j][side]
        if side=="after":
            assert buf==(ROOT/"builds/stack/source/fs/seq_file.c").read_bytes()
    original=page.viewport_size
    for width in [1370,375]:
        page.set_viewport_size({"width":width,"height":910})
        page.locator("#binary-pair").scroll_into_view_if_needed()
        photo("pair-sources",width)
    page.set_viewport_size(original)
    page.set_input_files("#after-files",{"name":"unknown","mimeType":"application/octet-stream","buffer":b"unknown"})
    assert not page.locator("[data-exportpair]").count()
    page.click("#compare-files")
    page.wait_for_function("()=>document.getElementById('paired-versions').textContent.includes('matching set')")
    assert not page.locator("[data-pairafter]").count()
    assert page.input_value("#build")=="mib"
    tab("overview")
    identify([ROOT/"builds/base/bzImage",ROOT/"builds/mib/bzImage"],"No recorded build")
    assert page.input_value("#build")=="mib"
    identify([ROOT/"builds/base/modules"/name,ROOT/"builds/base/bzImage"],"Verified 2 files")
    assert page.input_value("#build")=="base"
    if "guided" in builds and (ROOT/"analysis/reliability/guided.json").exists():
        choose("guided")
        tab("learning")
        assert "new identities" in page.inner_text("#main")
        ask("Show first-seen functions","the filter retained")
        if page.locator('#view [data-ask="Show first appearances"]').count():
            ask("Show first appearances","same name and module")
            ask("Show first appearances armbase","opening brace")
            for build in ("armplus","rvbase"):
                if build in builds:
                    ask("Show first appearances "+build,"Predictions saved before registration")
                    samples=page.locator('#response .reply-grid [data-reply]').filter(has_text=re.compile(r"(Gained|Lost|Miss|Match) · "))
                    assert samples.count()>0,build
                    samples.first.click()
                    assert "Verified compiler entry" in page.inner_text("#response")
                    if page.locator('#view [data-ask="Show confidence audit"]').count():
                        ask("Show confidence audit","mean squared probability")
                        ask("Show confidence audit "+build,"Brier")
                        review=page.locator('#response .reply-grid [data-reply]').filter(has_text="First check")
                        if review.count():
                            review.first.click()
                            assert "Verified compiler entry" in page.inner_text("#response")
        if page.locator('#view [data-ask^="Path history for"]').count():
            ask("Where is start_kernel?","init/main.c")
            page.click('#response [data-ask^="Path history for"]')
            assert "First label" in page.inner_text(".path-run")
            ask("Path history for rcu_exp_wait_wake.cold in vmlinux","earlier builds only")
            with page.expect_download() as event:
                page.click("#response [data-savehistory]")
            saved_history=json.loads(Path(event.value.path()).read_bytes())
            assert len(saved_history["rows"])==len(builds)
            assert saved_history["symbol"]=="rcu_exp_wait_wake.cold"
            if page.locator('#response [data-ask^="Line history for"]').count():
                ask("Line history for seq_put_decimal_ull_width in vmlinux","exact entries")
                page.click("#response .path-step details summary >> nth=0")
                assert "Most recent" in page.inner_text("#response")
                with page.expect_download() as event:
                    page.click("#response [data-savehistory]")
                saved_lines=json.loads(Path(event.value.path()).read_bytes())
                assert all(r["unit"]=="line" for r in saved_lines["rows"])
                assert all(r.get("actual")==r["source"][1]+":"+str(r["source"][2])
                           for r in saved_lines["rows"] if r.get("source"))
                assert any(r["state"]=="correct" for r in saved_lines["rows"])
                ask("Path history for rcu_exp_wait_wake.cold in vmlinux","earlier builds only")
            for i,r in enumerate(saved_history["rows"]):
                if r["state"]!="wrong":
                    continue
                assert r["prediction"]!=r["source"][1]
                page.click(f'#response .path-step [data-reply="{i}"]')
                assert page.input_value("#build")==r["build"]
                page.wait_for_function("s=>document.querySelector('.source-title')?.innerText.includes(s)",arg=r["source"][1])
                page.wait_for_function("s=>document.querySelector('#spot .n')?.innerText===s",arg=str(r["source"][2]))
                break
            choose("guided");tab("learning")
        if (ROOT/"analysis/residuals/guided.json").exists():
            ask("Show forecast errors","training outcomes")
    if "plainopt" in builds:
        choose("plainopt")
        ask("CONFIG_FUNCTION_TRACER","= n")
        ask("Show the error bands","training outcomes")
    if (ROOT/"results/postgres/fields.json.gz").is_file():
        choose("base")
        ask("Show PostgreSQL trace","PostgreSQL function trace")
        page.locator("#response [data-reply]").first.click()
        page.wait_for_selector("#spot")
    if (ROOT/"results/postgres/panel.json").is_file():
        choose("tuned")
        tab("apps")
        page.get_by_text("PostgreSQL durable updates",exact=True).first.click()
        page.wait_for_function("()=>document.querySelector('#response').innerText.includes('64-commits')")
        ask("Compare PostgreSQL builds","adapted vs tuned")
    if (ROOT/"results/storage/base/ext4.json").is_file():
        choose("base")
        ask("Show filesystem checks","Git tree")
        page.locator("#response [data-reply]").filter(has_text="ext4").first.click()
        page.wait_for_function("()=>document.querySelector('#response').innerText.includes('ext4 filesystem')")
        page.locator("#response [data-reply]").first.click()
        page.wait_for_selector("#spot")
        assert "fs/ext4/" in page.inner_text("#main")
    if (ROOT/"models/localizer/armbase.json").is_file() and "armbase" in builds:
        choose("armbase")
        tab("learning")
        ask("Show source ranking","Source ranking with hidden paths")
        assert page.locator("#response [data-reply]").count()>0
        page.locator("#response [data-reply]").first.click()
        page.wait_for_selector("#spot")
        if (ROOT/"models/review/armbase.json").is_file():
            ask("Show review order","Review order for source files")
            n=json.loads((ROOT/"models/review/armbase.json").read_text())["offers"]
            assert f"{n//100:,} of {n:,}" in page.inner_text("#response")
            page.locator("#response [data-reply]").first.click()
            page.wait_for_selector("#spot")
            ask("Show review order 5%","The review limit is 5%")
        ask("Show source ranking for build mib","verified")
        assert page.input_value("#build")=="mib"
    if "broadstack" in builds:
        choose("broadstack")
        ask("Which modules actually ran?","CramFS")
        page.locator("#response [data-reply]").filter(has_text="brd.ko").first.click()
        page.wait_for_function("()=>document.querySelector('#response').innerText.includes('loaded and removed this module')")
        page.locator("#response [data-reply]").filter(has_text="brd_submit_bio").first.click()
        page.wait_for_function("()=>document.querySelector('.source-title')?.innerText.includes('drivers/block/brd.c')")
        assert "drivers/block/" in page.inner_text("#main")
        ask("Show minix.ko","fs/minix/minix.ko")
        ask("Which modules ran on the wider baseline?","CramFS")
        assert page.input_value("#build")=="broadbase"
    if "zpages" in builds:
        changed=ROOT/"builds/zpages/modules/drivers/block/zram/zram.ko"
        shared=ROOT/"builds/zpages/bzImage"
        identify(shared,"shared by")
        assert "Next file to check · drivers/block/zram/zram.ko" in page.inner_text("#response")
        identify([shared,changed],"Verified 2 files")
        assert page.input_value("#build")=="zpages"
        identify([shared,ROOT/"builds/broadbase/modules/drivers/block/zram/zram.ko"],"Verified 2 files")
        assert page.input_value("#build")=="broadbase"
        if "joint" in builds:
            optimized=ROOT/"builds/broadopt/bzImage"
            identify(changed,"shared by")
            identify(optimized,"shared by")
            identify([optimized,changed],"Verified 2 files")
            assert page.input_value("#build")=="joint"
            tab("overview")
            assert page.locator("#joint-jobs tbody tr").count()==5
            for w,h in [(390,870),(1440,1000)]:
                page.set_viewport_size({"width":w,"height":h})
                photo("joint",w)
            with page.expect_download() as saved_joint:
                page.locator("[data-savejoint]").click()
            proof=json.loads(Path(saved_joint.value.path()).read_text())
            assert proof["observed"]==json.loads((ROOT/"results/joint/observed.json").read_text())
            ask("joint results","interaction")
            ask("joint results zd_sql","absolute error")
            ask("joint results ze_pack","no forecast")
            identify([shared,changed],"Verified 2 files")
        else:
            identify(changed,"Verified drivers/block/zram/zram.ko")
        assert page.input_value("#build")=="zpages"
        tab("overview")
        assert page.locator("#zram-jobs tbody tr").count()==8
        assert page.locator("#mounted-ops tbody tr").count()==5
        for w,h in [(390,870),(1440,1000)]:
            page.set_viewport_size({"width":w,"height":h})
            photo("zram",w)
        with page.expect_download() as saved_zram:
            page.locator("[data-savezram]").click()
        check=json.loads(Path(saved_zram.value.path()).read_text())
        assert check["outcomes"]==json.loads((ROOT/"results/zpages/evaluation.json").read_text())
        assert check["module"]["unchanged"]+1==len(json.loads((ROOT/"builds/zpages/build.json").read_text())["modules"])
        ask("zram mounted","median absolute")
        ask("zram mounted zd_sql","Group 7")
        ask("zram mounted ze_pack","withheld its forecast")
        ask("zram native","Identical code")
        ask("zram pruned","Write pair 7")
        ask("Show zram.ko","loaded and removed")
        page.locator("#response [data-reply]").filter(has_text="View module inputs").click()
        page.wait_for_function("()=>document.querySelector('#response').innerText.includes('Kbuild linked')")
        page.locator("#response [data-reply]").filter(has_text="zram_drv.c").first.click()
        page.wait_for_function("()=>document.querySelector('.source-title')?.innerText.includes('drivers/block/zram/zram_drv.c')")
        ask("Show zram.ko","loaded and removed")
        entry=page.locator("#response [data-reply]").filter(has_text="zram_free_page").first
        lineno=entry.inner_text().strip().rsplit(":",1)[-1]
        assert lineno.isdigit()
        entry.click()
        page.wait_for_function("line=>document.querySelector('#spot .n')?.innerText===line",arg=lineno)
        assert "drivers/block/zram/" in page.inner_text("#main")
        ask("What changed in zram?","boot file")
    if "broadpilot" in builds and "broadcov" in builds:
        choose("broadpilot")
        tab("source")
        ask("Show IOMMU diagnostics","IOMMU diagnostic control")
        ask("Show coverage for mm/memory.c","broadpilot")
        page.locator("#response [data-open-current]").first.click()
        page.wait_for_selector("#wide-recording")
        assert "diagnostic pilot" in page.locator("#wide-recording").inner_text()
    if "broadcov" in builds:
        choose("broadcov")
        tab("source")
        ask("Show coverage for mm/memory.c","broadcov")
        page.locator("#response [data-open-current]").first.click()
        page.wait_for_selector("#wide-recording")
        assert page.locator("#recording").count()==0
    if "broadopt" in builds:
        choose("broadopt")
        tab("overview")
        ask("What did the compiler add?","module binaries matched")
        if (ROOT/"results/wide-apps/postgres.json").exists():
            tab("apps")
            ask("How did PostgreSQL do?","broadbase and broadopt")
    if "rvbase" in builds:
        identify(ROOT/"builds/rvbase/Image","Verified Image")
        assert page.input_value("#build")=="rvbase"
        assert "RISC-V" in page.inner_text("#identity")
        ask("How did Redis do on RISC-V?","Redis")
        assert page.input_value("#build")=="rvstack"
    tab("learning")
    if page.locator('button[data-ask="Show native counters"]').count():
        ask("Show native counters","Native CPU time")
        ask("Native counters broadbase/network/memory","broadbase/network/memory")
        ask("Estimate formatter 0 0 0 2 1 0 3 5 341 10294","Closest observed mix")
        for w,h in ((375,910),(1370,910)):
            page.set_viewport_size({"width":w,"height":h})
            photo("formatter",w)
        ask("Estimate formatter 18446744073709551615","Estimate withheld")
        ask("Estimate formatter 18446744073709551616","unsigned")
        print("Verified native counter estimates and abstention",flush=True)
        if page.locator('button[data-ask="Show native combination"]').count():
            ask("Show native combination","reserved mixes")
            ask("Show native combination base/files/memory","general single-digit path")
            ask("Show native combination control/padded","Artificial control")
            print("Verified native comparison and sample forecasts",flush=True)
        if (ROOT/"results/formatter-kernel.json").is_file():
            ask("Show formatter transfer","The first test was")
            ask("Show formatter transfer redis","wrapper calls")
            for w,h in ((375,910),(1370,910)):
                page.set_viewport_size({"width":w,"height":h})
                photo("transfer",w)
            ask("Compare substitution redis","of 7 pairs lower")
            print("Verified kernel transfer and both matched comparisons",flush=True)
            if (ROOT/"results/entry-scope.json").is_file():
                ask("Show entry scope","The first score covers ten reserved jobs")
                ask("Show entry scope pidstat","decimal and")
                for w,h in ((375,910),(1370,910)):
                    page.set_viewport_size({"width":w,"height":h})
                    photo("scope",w)
            if (ROOT/"results/collector-transfer.json").is_file():
                ask("Show collector transfer","On five untested combinations")
                modes=page.locator('#response .reply-grid [data-reply]').filter(has_text=re.compile(r"· (combined|isolated)"))
                assert modes.count()==6
                for w,h in ((375,910),(1370,910)):
                    page.set_viewport_size({"width":w,"height":h})
                    photo("collector-transfer",w)
                modes.filter(has_text="Network counters · combined").click()
                assert "With 60 observations" in page.inner_text("#response")
                page.locator('#response .reply-grid [data-reply]').filter(has_text="Compare both contexts").click()
                response=page.inner_text("#response")
                assert response.count("of 7 pairs lower")==2, response
                assert "pairwrite / digits" in response and "reportpair / stack" in response
                print("Verified all six collector combinations and the two network contrasts",flush=True)
            if "fieldmix" in builds and (ROOT/"results/fieldmix-matched.json").is_file():
                ask("Show mixed formatter","Four reporting jobs")
                ask("Show mixed formatter procstat","Entries per million")
                for w,h in ((375,910),(1370,910)):
                    page.set_viewport_size({"width":w,"height":h})
                    photo("mixed",w)
    for target in ["broadopt","armplusstack","rvstack"]:
        if target in builds:
            choose(target)
            tab("learning")
            ask("Show one test","Binary weights only")
            assert page.input_value("#build")==target
    if "armplus" in builds:
        identify(ROOT/"builds/armplus/Image","Verified Image")
        assert page.input_value("#build")=="armplus"
        ask("Show compiler probes","Learned order")
        ask("Show compiler probes 4","4 requests")
        ask("Show compiler probes 32","outside primary")
        if "armplusstack" in builds:
            ask("How did Redis do on the wider Arm64 build?","Redis")
            assert page.input_value("#build")=="armplusstack"
    if "armstack" in builds:
        identify(ROOT/"builds/armstack/Image","Verified Image")
        assert page.input_value("#build")=="armstack"
        assert "Arm64" in page.inner_text("#identity")
        ask("How did Redis do?","Redis")
        if (ROOT/"models/module-fit/armstack.json").is_file():
            ask("Show module ranking","opening brace")
    if "coverage" in builds:
        choose("coverage");tab("source")
        page.wait_for_selector("#spot")
        assert page.locator("#code-pane span.hit").count()>0
        if (ROOT/"results/exposure/summary.json").exists():
            n=len(json.loads((ROOT/"results/exposure/summary.json").read_text())["labels"])
            assert page.locator("#recording option").count()==n
            for i in (*range(2,n+1),1):
                page.select_option("#recording",str(i))
                page.wait_for_function("i=>document.querySelector('#recording')?.value===String(i)&&!document.querySelector('#download').disabled",arg=i)
                page.wait_for_selector("#spot")
            ask("Show combined coverage",str(n)+" coverage recordings")
            ask("Which branches were covered in mm/memory.c?","Branch edges")
        tab("workloads")
        assert "aggregate line counts" in page.inner_text("#view")
    if "stack" in builds:
        choose("stack");tab("source");page.wait_for_selector("#spot")
        assert page.locator("#code-pane span.hit").count()==0
        if (ROOT/"results/tree.json.gz").exists():
            ask("Show release inventory","86,682 regular files")
            assert page.locator("#response [data-reply]").count()>25
            page.locator("#response [data-reply]").first.click()
            assert page.locator("#response [data-reply]").count()==len(builds)
            ask("Which builds compiled mm/memory.c?","Build evidence for mm/memory.c")
            assert page.locator("#response [data-reply]").count()==len(builds)
        if (ROOT/"analysis/file-jobs/stack.json").exists():
            ask("Which jobs cover mm/memory.c?","training jobs reached")
            page.click("#response [data-open-current]")
            page.locator("#code-pane").get_by_role("button",name="Compare builds",exact=True).click()
            assert "Build evidence for mm/memory.c" in page.inner_text("#response")
            page.locator("#code-pane").get_by_role("button",name="Choose workloads",exact=True).click()
            assert "Workloads for mm/memory.c" in page.inner_text("#response")
            assert 0<page.locator("#response [data-reply]").count()<=4
        if (ROOT/"dependencies/stack.json").exists():
            ask("Which objects use include/linux/mm.h?","Kbuild")
            with page.expect_download() as info:
                page.click("#response [data-readers]")
            record=json.loads(info.value.path().read_text())
            assert len(record["readers"])>500 and record["build"]=="stack"
            assert record["image"]==json.loads((ROOT/"builds/stack/build.json").read_text())["image"]
            ask("Is CONFIG_SMP enabled?","CONFIG_SMP = y")
        if (ROOT/"analysis/budgets/stack.json").exists():
            tab("learning")
            page.locator("#replay-limit").focus()
            page.keyboard.press("Home")
            assert page.inner_text("#replay-jobs")=="0 / 25 jobs"
            page.keyboard.press("ArrowRight")
            assert "Job 1" in page.inner_text("#replay-view")
            page.keyboard.press("End")
            assert page.inner_text("#replay-jobs")=="25 / 25 jobs"
            page.click("#replay-view button")
            assert page.locator("#response [data-reply]").count()==25
            page.focus("#replay-limit")
            page.keyboard.press("Home")
            for _ in range(4):
                page.keyboard.press("ArrowRight")
            photo("replay",page.viewport_size["width"])
            tab("source")
        if (ROOT/"analysis/locations/stack.json").exists():
            ask("Show the location model","Learning source locations")
            ask("Predict the path for start_kernel","matching file")
        if (ROOT/"analysis/stack/history.json").exists():
            ask("Which earlier changes were reused?","Learning from earlier changes")
        if (ROOT/"results/applications/stack/scores.json").exists():
            ask("What did NGINX do?","nginx replies=96")
            ask("What about fio?","verified=8388608")
            ask("What did Kbuild do?","kobject-example=")
            tab("apps")
            assert "io_uring" in page.inner_text("#view")
            tab("source")
        if (ROOT/"results/exporter/scores.json").exists():
            ask("How did Prometheus do?","All enabled collectors")
    if opts.archive.exists() and page.locator("#attach").count():
        compact="COMPACT" in page.locator(".brand small").inner_text()
        if compact:
            choose("base")
            omitted="drivers/gpu/drm/i915/display/dvo_ch7017.c"
            ask("Open "+omitted)
            page.click("#response [data-open-current]")
            page.wait_for_selector("#code-pane:has-text('Source on demand')")
            assert page.is_disabled("#download")
        target="arch/m68k/kernel/setup.c"
        ask("Open "+target,"no source mapping")
        page.click("#response [data-open-current]")
        assert "outside the mappings" in page.inner_text("#code-pane")
        page.set_input_files("#archive",ROOT/"builds/base/bzImage")
        page.wait_for_selector("#alert:has-text('Unrecognized release archive')")
        page.set_input_files("#archive",opts.archive)
        page.wait_for_selector("#spot")
        assert "Release file" in page.inner_text("#code-pane")
        assert hashlib.sha256(saved()).hexdigest()=="ccfa98de4e5e383f64fa6f2fe98edf439b9580b648ff664d3e828f9176bb846f"
        page.fill("#symbol","arch/m68k/kernel/setup.c")
        page.wait_for_selector("#matches [data-match]")
        page.click("#matches [data-match]:first-child")
        page.wait_for_selector("#spot")
        assert "setup.c" in page.inner_text("#code-pane")
        if compact:
            ask("Open "+omitted)
            page.click("#response [data-open-current]")
            page.wait_for_selector("#spot")
            page.wait_for_function("()=>!document.querySelector('#download').disabled")
            import gzip
            files=json.loads(gzip.decompress((ROOT/"builds/base/index.json.gz").read_bytes()))["sources"]
            assert hashlib.sha256(saved()).hexdigest()==files[omitted]
            print("verified mapped source on demand",omitted,flush=True)
        print("verified release-only path from",opts.archive.name,flush=True)
    for key in builds:
        choose(key);tab("overview")
        page.click("#inspect")
        assert json.loads((ROOT/"builds"/key/"build.json").read_text())["image"] in page.inner_text("#inspect-body")
        page.click("#inspect")
        for section in ["learning","workloads","apps","source"]:
            tab(section)
            if section=="source":page.wait_for_selector("#spot")
    assert requests==[source], requests
    if errors:raise AssertionError(errors[:4])
    b.close()
    print(json.dumps(dict(builds=builds,views=views,requests=requests,errors=errors)))
