"""Build and exhaustively test the self-contained prompt studio."""
from argparse import ArgumentParser
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from language import DEFAULTS, LANGUAGE, ROOT, choices, command, name, require
from packed_reader import COLUMNS
from table.reader import BASE as TABLE_BASE
from wide_reader import BASE, RULES

STUDIO = ROOT/"studio"
OUTPUT = ROOT/"Studio.html"


def read(path):
    return json.loads((ROOT/path).read_bytes())


def data():
    all_policies = read("compact/validation.json")["results"]
    policies = {item["policy"]: {k: item["fields"][k] for k in COLUMNS} for item in all_policies.values()}
    # Directory enumeration differs across Git, ZIP extraction and filesystems.
    examples = {p.name: (p/"prompt.txt").read_text().strip() for p in sorted((ROOT/"examples").iterdir())}
    templates = {p.stem: p.read_text().strip() for p in sorted((ROOT/"source").glob("*.inc"))}
    templates["aggregate"] = (ROOT/"table/aggregate.inc").read_text().strip()
    payload = dict(fixed=b64encode((ROOT/"wide/proof-apps").read_bytes()[4096:]).decode(),
                   previous=b64encode((ROOT/"wide/proof-pipe").read_bytes()[4096:]).decode(),
                   pipe=b64encode((ROOT/"table/proof-table").read_bytes()[4096:]).decode(),
                   tableBase=TABLE_BASE,
                   source=templates, rules=RULES, base=BASE, language=LANGUAGE, examples=examples,
                   policies=policies, instructions=["Frame length", "Check length", "Header word",
                       "Minimum level", "Maximum level", "Device and event", "Subtract lower bounds",
                       "Check permitted bits", "Admit", "Reject"])
    return payload


def engine():
    payload = json.dumps(data(), separators=(",", ":")).replace("</", "<\\/")
    return "const DATA="+payload+";\n"+(STUDIO/"engine.js").read_text()


def identities():
    from chain import prompt
    from chain_cases import panel
    from evidence import load
    from table.panel import queries
    from support import h
    from wide_reader import source
    records = read("wide/validation.json")["fixed"]
    policies = read("compact/validation.json")["results"]
    for k in LANGUAGE:
        for bits in choices():
            key = name(k, bits)
            ref = (records if k != "gate" else policies)[key]
            yield [command(k, bits, DEFAULTS[k][1]).decode(), ref["policy" if k == "gate" else "elf"], ref["source"]]
    for (_, _, spec, _), (elf, code) in zip(panel(), load(ROOT/"wide/queries.json.gz"), strict=True):
        yield [prompt(*spec).decode(), elf, code, True]
    files = load(ROOT/"table/queries.json.gz")
    recovery = load(ROOT/"table/recovery.json.gz")
    for (_, spec, _, _), row, code in zip(queries(), files, recovery, strict=True):
        yield [prompt(*spec).decode(), row[3], code]
    for example in ("stats", "histogram", "annotate"):
        folder = ROOT/"table"/example
        yield [(folder/"prompt.txt").read_text().strip(), h((folder/"app").read_bytes()),
               h((folder/"recovered.c").read_bytes())]
    for folder in sorted((ROOT/"examples").iterdir()):
        k = folder.name
        app = ROOT/("compact/admit.cbpf" if k == "gate" else f"wide/examples/{k}/app")
        raw = app.read_bytes()
        yield [(folder/"prompt.txt").read_text().strip(), h(raw), h(source(raw)), k == "pipe"]


def test_engine(page):
    rows = list(identities())
    for i in range(0, len(rows), 128):
        result = page.evaluate("""async rows => {
          for (const [q,h,c,previous] of rows) {
            const r=await predict(q,previous), got=await sha(encoder.encode(r.source));
            if(r.digest!==h||got!==c)return [q,r.digest,h,got,c,r.source.slice(0,340)];
          }
          return null;
        }""", rows[i:i+128])
        require(not result, ("studio and native files differ", result))
    print("Matched", len(rows), "pairs of binary and C identities")


def engine_only():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        html = "<meta charset=utf-8><script>"+engine()+"</script>"
        b = pw.chromium.launch(executable_path=shutil.which("chromium"))
        tab = b.new_page(offline=True)
        memory_page(tab, html)
        test_engine(tab)
        b.close()


def memory_page(tab, html):
    # In-memory document with Web Crypto available. This .test address
    # is intercepted entirely by the test, and the browser is offline.
    url = "https://proof.test/studio"
    tab.route(url, lambda route: route.fulfill(status=200, content_type="text/html", body=html))
    tab.goto(url)


def report():
    first = read("timing/results.json")["groups"]
    wide = read("wide/results.json")
    packed = read("compact/results.json")["results"]
    tables = read("table/results.json")["groups"]
    stats = dict(first={k: dict(prompts=o["prompts"], median=o["median"]) for k, o in first.items()},
                 batch=read("many/results.json")["results"]["256"],
                 guest=wide["guest"]["changes"]["bundle"],
                 fresh=wide["host"]["fresh_bundle"]["original"],
                 symbols=wide["host"]["cases"]["fresh-symbols"]["speedup"]["original"],
                 pipeWins=wide["host"]["groups"]["pipe"]["ratios"]["gcc"]["faster"],
                 table={key: tables[key] for key in ("primary", "all", "aggregate")},
                 sockets={k: dict(retained=x["retained"], packets=x["packets"],
                                  single={"compact_vs_none": x["single"]["compact_vs_none"]})
                          for k, x in packed.items()})
    page = (STUDIO/"index.html.in").read_text()
    for name, content in (("STYLE", (STUDIO/"style.css").read_text()), ("ENGINE", engine()),
                          ("RESULTS", "const STATS="+json.dumps(stats, separators=(",", ":"))+";"),
                          ("UI", (STUDIO/"ui.js").read_text())):
        require(page.count("/*"+name+"*/") == 1, "missing page placeholder")
        page = page.replace("/*"+name+"*/", content)
    return page


def browser_test(html, screenshots=None):
    from playwright.sync_api import sync_playwright
    errors = []
    with sync_playwright() as pw, TemporaryDirectory() as d:
        b = pw.chromium.launch(executable_path=shutil.which("chromium"))
        tab = b.new_page(offline=True, accept_downloads=True, viewport={"width": 1350, "height": 960})
        tab.on("pageerror", lambda e: errors.append(str(e)))
        tab.on("request", lambda r: errors.append(r.url) if r.url != "https://proof.test/studio" else None)
        memory_page(tab, html)
        tab.wait_for_selector("#native:enabled", timeout=5000)
        if screenshots:
            screenshots.mkdir(parents=True, exist_ok=True)
            tab.screenshot(path=screenshots/"desktop.png", full_page=True)
            tab.set_viewport_size({"width": 390, "height": 930})
            tab.screenshot(path=screenshots/"phone.png")
        test_engine(tab)
        samples = [(p.name, p) for p in sorted((ROOT/"examples").iterdir())]
        samples += [("pipe", ROOT/"table"/x) for x in ("stats", "histogram")]
        for k, p in samples:
            tab.locator(f'[data-key="{k}"]').click()
            text = (p/"prompt.txt").read_text().strip()
            if p.name in ("stats", "histogram"):
                tab.locator("#prompt").fill(text)
            tab.wait_for_function("k=>completed?.info.key===k", arg=k)
            tab.wait_for_function("q=>completed?.info.text===q", arg=text)
            for field in ("bytes", "c", "run"):
                tab.locator(f'[data-mode="{field}"]').click()
                require(len(tab.locator("#inspector").inner_text()) > 50, "short inspection")
            for button in ("native", "source"):
                with tab.expect_download(timeout=5000) as event:
                    tab.locator("#"+button).click()
                dest = Path(d)/(k+button)
                event.value.save_as(dest)
                folder = ROOT/"compact" if k == "gate" else ROOT/"wide/examples"/k
                if k == "pipe":
                    folder = ROOT/"table/annotate" if p.name == "pipe" else p
                expected = folder/("recovered.c" if button == "source" else
                                   "admit.cbpf" if k == "gate" else "app")
                require(dest.read_bytes() == expected.read_bytes(), ("file download", k, button))
            bad = bytearray((Path(d)/(k+"native")).read_bytes())
            bad[0] ^= 1
            tab.locator("#image").set_input_files(dict(name="damaged", mimeType="application/octet-stream",
                                                       buffer=bytes(bad)))
            tab.wait_for_function("()=>document.querySelector('#status').textContent.startsWith('File not recognized')")
            require(tab.locator("#source").is_disabled(), "unknown file accepted")
            tab.locator("#prompt").fill("missing prompt")
            tab.locator("#image").set_input_files(Path(d)/(k+"native"))
            tab.wait_for_function("()=>document.querySelector('#status').textContent.includes('Recovered')")
            require(tab.locator("#prompt").input_value() == (p/"prompt.txt").read_text().strip(),
                    "readback from imported file")
            tab.locator("#grammar summary").click()
            if k != "pipe":
                tab.locator("#phrases button").last.click()
                tab.wait_for_selector("#native:enabled", timeout=3000)
            for quick in tab.locator("#quick button").all():
                quick.click()
                tab.wait_for_selector("#native:enabled", timeout=3000)
            tab.locator("#prompt").fill("invalid")
            tab.wait_for_selector("#native:disabled")
            require(tab.locator("#source").is_disabled() and not tab.locator("#digest").inner_text(),
                    "invalid prompt left stale downloads")
        previous = ROOT/"wide/examples/pipe/app"
        tab.locator("#image").set_input_files(previous)
        tab.wait_for_function("()=>completed?.info.previous===true")
        require(tab.locator("#digest").inner_text() == sha256(previous.read_bytes()).hexdigest(),
                "import changed the earlier table program")
        tab.locator('[data-key="pipe"]').click()
        tab.wait_for_selector("#native:enabled")
        tab.locator('[data-mode="bytes"]').click()
        checks = 0
        for width in (1440, 1152, 1024, 961, 960, 840, 791, 790, 760, 640, 481, 480, 390, 360, 320):
            tab.set_viewport_size(dict(width=width, height=900))
            checks += tab.evaluate("""() => {
              let count=0;
              for(const key of Object.keys(groups)){
                $('#group').value=key;
                for(const selected of ['create','first','run']){
                  phase=selected;plot();
                  if(document.documentElement.scrollWidth>innerWidth ||
                      !$$('.rail i').every(el=>el.offsetWidth<=el.parentElement.offsetWidth && el.offsetWidth>0))
                    throw Error('chart '+key+' '+selected+' '+innerWidth);
                  count++;
                }
              }
              for(const opt of $('#rate').options){
                $('#rate').value=opt.value;impact();
                if(document.documentElement.scrollWidth>innerWidth ||
                    $('#admitted').textContent!==fmt(STATS.sockets[opt.value].retained)+' delivered')
                    throw Error('case '+opt.value);
                count++;
              }
              return count;
            }""")
        require(not errors, errors)
        b.close()
        print(checks, "responsive chart states,", 2*len(samples), "matching downloads, no remote requests")


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    cli.add_argument("--browser", action="store_true")
    cli.add_argument("--screenshots", type=Path)
    args = cli.parse_args()
    page = report()
    if args.write:
        OUTPUT.write_text(page)
    require(OUTPUT.read_bytes() == page.encode(), "stale studio")
    if args.browser:
        browser_test(page, args.screenshots)
    print(OUTPUT.name, len(page.encode()), sha256(page.encode()).hexdigest())


if __name__ == "__main__":
    main()
