"""Optional offline end-to-end check using headless Chromium and an intercepted origin."""
from argparse import ArgumentParser
from base64 import b64decode
import shutil
from pathlib import Path

from shared import check, sha
from .bundle import HTML, data, render


def exercise(payload, html, chromium=None):
    from playwright.sync_api import sync_playwright

    failures = []
    direct = recovered = visited = 0
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=chromium or shutil.which("chromium"),
                                     headless=True, args=["--disable-background-networking"])
        context = browser.new_context(viewport={"width":1370,"height":900}, offline=True,
                                      service_workers="block", accept_downloads=True)
        page = context.new_page()
        page.set_default_timeout(15000)
        url = "https://proof.invalid/"
        body = [html]

        def route(request):
            if request.request.url == url:
                request.fulfill(body=body[0], content_type="text/html; charset=utf-8")
            else:
                failures.append("unexpected request")
                request.abort()

        context.route("**/*", route)
        page.on("pageerror",lambda e: failures.append(str(e)))
        page.goto(url)
        el = page.locator

        def tab(key):
            el(f'[data-tab="{key}"]').click()

        def download(selector, digest):
            with page.expect_download() as response:
                el(selector).click()
            received = response.value
            check(sha(Path(received.path()).read_bytes())==digest,"download mismatch")
            received.delete()

        def size(width):
            page.set_viewport_size({"width":width,"height":835})
            check(page.evaluate("""() => !['body','header','main','#content'].some(s=>{
                const x=document.querySelector(s);return x.scrollWidth>x.clientWidth+1;
            })"""),"layout overflow at "+str(width))

        el("#download:enabled").wait_for()
        el("#try").click()
        check("proof.py ask" in el("dialog").inner_text(),"own prompt instructions")
        page.keyboard.press("Escape")
        el("#stdin").fill("SET a 31\nGET a\nCOUNT\n")
        el("#simulate").click()
        check(el("#stdout").text_content()=="31\n1\n","custom simulation")
        el("#reset").click()
        check("Matches reference" in el("#preview-result").inner_text(),"restore sample")
        el("#expand").click()
        check(el("#expand").get_attribute("aria-expanded")=="true","request expansion")

        for a in payload["apps"]:
            el('[data-app="'+a["target"]+'"]').click()
            if el("#variant").count():
                el("#variant").select_option(a["key"])
            el("#download:enabled").wait_for()
            check(a["sha"][:12] in el("#sha").inner_text(),"unexpected selected app")
            if not el("#example").count():
                tab("try")
            for i in range(2):
                el("#example").select_option(str(i))
                check("Matches reference" in el("#preview-result").inner_text(),a["key"]+" sample "+str(i))
            if a.get("live"):
                el("#empty").click()
                check(el("#stdin").input_value()==el("#stdout").text_content()=="","session reset")
                commands,replies = map(b64decode,a["sample"][0])
                for command in commands.decode().splitlines():
                    el("#command").fill(command)
                    el("#command").press("Enter")
                    check("Waiting for input" in el("#preview-result").inner_text(),"session ended early")
                check(el("#stdout").text_content()==replies.decode(),"interactive replies")
            download("#download",a["sha"])
            direct += 1
            tab("model")
            download("#plan-file",a["plan_sha"])
            tab("source")
            for kind in ("readable","recovered"):
                el("#source-mode").select_option(kind)
                check("int main(void)" in el(".source").inner_text(),"recovered entry point")
                download("#source-file",a["files"][kind]["sha"])
                recovered += 1
            tab("measure")
            if not payload["demo"]:
                check("NaN" not in el("#pane").inner_text() and "Median of 24" in el("#pane").inner_text(),
                      "missing timing data for "+a["key"])
            tab("try")
        tab("model")
        check("normalized actions" in el("#pane").inner_text(),"model answer")
        tab("bytes")
        el("[data-target]").first.click()
        check(el("tr.selected").count()==1,"branch target")
        tab("try")
        for width in (980,790,601,390,360,320):
            size(width)
        el("#mobile").click()
        el("#search").fill("unavailable123")
        check(el("[data-app]").count()==0, "search")
        el("#close-drawer").click()
        check(el("#mobile").get_attribute("aria-expanded")=="false","drawer dismissal")
        el("#mobile").click()
        el("#search").fill("grayscale smoothing")
        el("[data-app]").click()
        el("#stdin").fill("abc")
        el("#simulate").click()
        check("Preview stopped" in el("#preview-result").inner_text(), "odd hex accepted")
        el("#results").click()
        check(el("[data-observation]").count()==len(payload["results"]), "result list")
        for i in range(len(payload["results"])):
            el(f'[data-observation="{i}"]').click()
            check("Attempt 1" in el("dialog").inner_text(),"missing attempt")
            el("#close").click()
            visited += 1
        el("#programs").click()
        el("#download:enabled").wait_for()

        # The page must keep all downloads unavailable if a held checksum is wrong.
        bad = next(a for a in payload["apps"] if a["target"]=="transact")
        bad["sha"] = "0"*64
        body[0] = render(payload)
        page.goto(url+"#"+bad["key"])
        page.reload()
        el("h1",has_text="Verification stopped").wait_for()
        check(el("#download").count()==0, "offered inconsistent file")
        browser.close()
    check(not failures,repr(failures))
    print(direct,"ELF downloads,",recovered,"C downloads,",2*direct,"examples,",visited,"model records,",
          "offline layout, input and integrity checks passed")


if __name__=="__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--demo",action="store_true")
    parser.add_argument("--chromium")
    args = parser.parse_args()
    payload = data(args.demo)
    html = render(payload)
    if not args.demo:
        check(HTML.read_bytes()==html,"release page differs")
    exercise(payload,html,args.chromium)
