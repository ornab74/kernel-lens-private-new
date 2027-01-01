"""Exercise the local prompt UI and compare generated files with the Linux writer."""

from argparse import ArgumentParser
from base64 import b64decode
from hashlib import sha256
from itertools import chain
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright

from wordpage import build, HERE, WORDS
from fit import require
import readback
import validate_words as study


def download(page, control, name):
    with page.expect_download() as evt:
        page.click("#"+control, delay=210)
    require(evt.value.suggested_filename == name, "download name")
    return evt.value.path().read_bytes()


def interact(page, root):
    writer = download(page, "writer", "proof-words")
    require(writer == (WORDS/"proof-words").read_bytes(), "wrong writer")
    require(sha256(writer).hexdigest() == page.text_content("#digest"), "wrong writer checksum")
    require(page.text_content("#decimal") == "37 = 0x25", "incorrect number")
    require(page.text_content("#c").encode() == (WORDS/"pixel.c").read_bytes(), "wrong source")
    p = root/"proof-words"
    p.write_bytes(writer)
    p.chmod(0o700)
    sample = download(page, "sample", "input.u8")
    require(len(sample) == 640*256 and sample[:256] == bytes(range(256)), "bad test pattern")
    first = download(page, "filter", "filter")
    require(first == (WORDS/"example-filter").read_bytes(), "wrong first filter")
    page.locator("#bits button").first.click()
    changed = download(page, "filter", "filter")
    require(len(first) == len(changed) and
            [(i, a ^ b) for i, (a, b) in enumerate(zip(first, changed)) if a != b] == [(517, 128)],
            "one bit did not change exactly one output bit")
    require("add 165" in page.input_value("#prompt"), "prompt not updated")
    page.locator("#number").press("Home")
    require(page.locator("#bits button").last.is_disabled(), "zero operand permits edit")
    page.locator("#split").press("End")
    require(page.input_value("#split") == "100", "wrong slider")
    page.locator("#split").press("Home")
    page.fill("#prompt", "add 85 then subtract 85")
    page.locator("#rows button").last.click()
    page.locator("#number").press("ArrowRight")
    require(page.input_value("#prompt") == "add 85 then subtract 86", "same numbers shared updates")
    for i in range(4):
        page.locator("#examples button").nth(i).click()
        prompt = download(page, "request", "prompt.txt")
        app = download(page, "filter", "filter")
        output = download(page, "expected", "expected.u8")
        c = download(page, "source", "pixel.c")
        require(page.input_value("#prompt").encode() == prompt, "different prompt")
        require(readback.source(app).encode() == c, "source mismatch")
        proc = subprocess.run([p], input=prompt, capture_output=True, timeout=10, check=True)
        require(proc.stdout == app, "wrong writer result")
        y = study.control(readback.decode(app))
        require(study.process(app, y, sample, root) and output == sample.translate(y), "pixels disagree")
    require(page.is_hidden("#inspector"), "fixed program still has a number")
    for invalid in ("", "invert then", "please do not invert", "add 0", "halve 2", "add 1"*200):
        page.fill("#prompt", invalid)
        require(all(page.is_disabled("#"+id) for id in ("filter", "request", "expected", "source")),
                "old program left enabled")
    page.fill("#prompt", "subtract 123 then subtract 245 then add 11 then add 255")
    for width in (1280, 1024, 971, 970, 826, 825, 650, 521, 520, 360, 320):
        page.set_viewport_size({"width": width, "height": 910})
        require(page.evaluate("document.documentElement.scrollWidth") == width, "page overflow")
        require(page.is_enabled("#filter"), "valid request refused")
    print("All four download sets, bit edits, invalid input and eleven viewport widths passed.", flush=True)


def parity(page):
    prompts = list(chain(study.single(), study.compositions()))
    require(len(prompts) == 6143, "missing cases")
    digest = sha256()
    for start in range(0, len(prompts), 128):
        group = prompts[start:start+128]
        rows = page.evaluate("""texts => texts.map(s=>{
            const r=words.write(s);
            return [btoa(String.fromCharCode(...r.image)),btoa(String.fromCharCode(...r.response)),r.c];
        })""", [prompt.decode() for prompt, _ in group])
        for (prompt, intended), (encoded, table, source) in zip(group, rows, strict=True):
            app = b64decode(encoded, validate=True)
            status, expected = study.write_prompt(prompt)
            require(status == 0 and expected == app and readback.decode(app) == intended,
                    f"writer difference on {prompt!r}")
            require(study.control(intended) == b64decode(table, validate=True) and
                    source == readback.source(app), "behavior or source mismatch")
            digest.update(sha256(prompt).digest()+sha256(app).digest())
    errors = page.evaluate("""texts => texts.filter(text=>{
        try { words.write(text); return true; } catch(error){ return false; }
    })""", [prompt.decode("latin-1") for prompt in study.rejected()])
    require(not errors, "unexpected acceptances")
    print(len(prompts), "browser files matched the native writer.", digest.hexdigest(), flush=True)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--full", action="store_true")
    args = cli.parse_args()
    data = (HERE/"Word-Writer.html").read_bytes()
    require(data == build(), "unexpected offline file")
    failures = []
    with TemporaryDirectory() as d, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page(offline=True, viewport={"width": 1280, "height": 960})
        page.on("pageerror", lambda e: failures.append(str(e)))
        page.on("request", lambda request: failures.append(request.url))
        page.set_content(data.decode())
        interact(page, Path(d))
        if args.full:
            parity(page)
        browser.close()
    require(not failures, str(failures))
    print("No requests or page errors.")
