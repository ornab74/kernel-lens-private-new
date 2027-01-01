"""Exercise the local prompt UI and compare generated files with the Linux writer."""

from argparse import ArgumentParser
from base64 import b64decode
from hashlib import sha256
from itertools import chain
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright

from wordpage import build, HERE, WORDS, LANES
from fit import require
import readback
import review
import lanes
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
    page.click("#packed")
    wide_changed = download(page, "filter", "filter-16")
    require(wide_changed == lanes.vector(changed) and
            page.locator("#rows .variable").all_text_contents() == ["A5"]*4 and
            "796–799" in page.text_content("#operand") and "517" in page.text_content("#effect"),
            "the selected byte did not propagate through the file")
    vector = download(page, "vectorWriter", "proof-lanes")
    require(vector == (LANES/"proof-lanes").read_bytes() and
            sha256(vector).hexdigest() == page.text_content("#vectorDigest"), "wrong vector model")
    page.locator("#bits button").first.click()
    wide = download(page, "filter", "filter-16")
    require(wide == (LANES/"example-vector").read_bytes() and
            [(i, a^b) for i,(a,b) in enumerate(zip(wide,wide_changed)) if a!=b] ==
            [(i,128) for i in (517,796,797,798,799)], "inconsistent five-bit change")
    require(download(page, "source", "pixel-16.c") == (LANES/"pixel.c").read_bytes(),
            "wrong packed source")
    require(page.input_value("#prompt") == (WORDS/"example.txt").read_text().strip(),
            "changing output format altered the prompt")
    require(study.process(wide, (WORDS/"expected.u8").read_bytes(), sample, root), "bad vector output")
    page.click("#single")
    page.locator("#number").press("Home")
    require(page.locator("#bits button").last.is_disabled(), "zero operand permits edit")
    page.locator("#split").press("End")
    require(page.input_value("#split") == "100", "wrong slider")
    page.locator("#split").press("Home")
    page.fill("#prompt", "add 85 then subtract 85")
    page.locator("#rows button").last.click()
    page.locator("#number").press("ArrowRight")
    require(page.input_value("#prompt") == "add 85 then subtract 86", "same numbers shared updates")
    page.click("#packed")
    require(page.locator("#rows button").last.get_attribute("aria-pressed") == "true",
            "selected clause lost on switch")
    page.click("#single")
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
        page.click("#packed")
        vector = download(page, "filter", "filter-16")
        require(vector == lanes.vector(app) and page.text_content("#c") == review.source(vector),
                "wrong vector result")
        require(study.process(vector, y, sample, root), "packed pixels disagree")
        page.click("#single")
    require(page.is_hidden("#inspector"), "fixed program still has a number")
    for invalid in ("", "invert then", "please do not invert", "add 0", "halve 2", "add 1"*200):
        page.fill("#prompt", invalid)
        for mode in ("packed", "single"):
            page.click("#"+mode)
            require(all(page.is_disabled("#"+id) for id in ("filter", "request", "expected", "source")),
                    "old program left enabled")
    page.fill("#prompt", "subtract 123 then subtract 245 then add 11 then add 255")
    for width in (1280, 1024, 971, 970, 826, 825, 650, 521, 520, 360, 320):
        page.set_viewport_size({"width": width, "height": 910})
        for mode in ("packed", "single"):
            page.click("#"+mode)
            require(page.evaluate("document.documentElement.scrollWidth") == width, "page overflow")
            require(page.is_enabled("#filter"), "valid request refused")
    print("Both layouts, four prompts, bit edits, invalid input and eleven widths passed.", flush=True)


def parity(page):
    prompts = list(chain(study.single(), study.compositions()))
    require(len(prompts) == 6143, "missing cases")
    digest, packed = sha256(), sha256()
    for start in range(0, len(prompts), 128):
        group = prompts[start:start+128]
        rows = page.evaluate("""texts => texts.map(s=>{
            const r=words.write(s), v=lanes.write(r);
            return [btoa(String.fromCharCode(...r.image)),btoa(String.fromCharCode(...r.response)),r.c,
                    btoa(String.fromCharCode(...v.image)),v.c];
        })""", [prompt.decode() for prompt, _ in group])
        for (prompt, intended), (encoded, table, source, wide, code) in zip(group, rows, strict=True):
            app = b64decode(encoded, validate=True)
            status, expected = study.write_prompt(prompt)
            require(status == 0 and expected == app and readback.decode(app) == intended,
                    f"writer difference on {prompt!r}")
            require(study.control(intended) == b64decode(table, validate=True) and
                    source == readback.source(app), "behavior or source mismatch")
            digest.update(sha256(prompt).digest()+sha256(app).digest())
            image = b64decode(wide, validate=True)
            native = subprocess.run([LANES/"proof-lanes"], input=app, capture_output=True,
                                    timeout=10, check=True)
            require(not native.stderr and native.stdout == image == lanes.vector(app) and
                    code == review.source(image), "different vector implementation")
            packed.update(sha256(app).digest()+sha256(image).digest()+study.control(intended))
    errors = page.evaluate("""texts => texts.filter(text=>{
        try { words.write(text); return true; } catch(error){ return false; }
    })""", [prompt.decode("latin-1") for prompt in study.rejected()])
    require(not errors, "unexpected acceptances")
    prior = json.loads((LANES/"evidence.json").read_bytes())
    require(packed.hexdigest() == prior["groups"]["text"]["ordered_sha256"], "vector cohort differs")
    print(len(prompts), "scalar files matched the native writer.", digest.hexdigest(), flush=True)
    print(len(prompts), "vector files matched the native writer.", packed.hexdigest(), flush=True)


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
