"""Exercise Bit Writer offline and compare its decoded ELF weights with the native process."""

from argparse import ArgumentParser
from base64 import b64decode, b64encode
from hashlib import sha256
import shutil
import subprocess
from tempfile import TemporaryDirectory
from pathlib import Path

from playwright.sync_api import sync_playwright

from bitpage import HERE, LAB, build, brain, direct
from pixels import require, split
import proof
import raster


def download(p, name, filename):
    with p.expect_download() as event:
        p.click("#"+name, delay=210)
    require(event.value.suggested_filename == filename, "wrong filename")
    return event.value.path().read_bytes()


def interactive(page, root):
    writer = download(page, "writer", "proof-brain")
    require(writer == brain.build() == brain.PROGRAM.read_bytes(), "wrong generator")
    require(page.text_content("#digest") == sha256(writer).hexdigest(), "wrong generator hash")
    generator, filter_path = root/"proof-brain", root/"filter"
    proof.write_new(generator, writer, executable=True)
    original = LAB/"example"
    require(download(page, "filter", "filter-x86_64") == (original/"predicted").read_bytes(),
            "wrong first example")
    page.click("#back")
    require(page.text_content("#progress") == "255 / 256", "step back")
    page.click("#next")
    require(page.text_content("#progress") == "256 / 256", "step forward")
    page.locator("#cursor").press("Home")
    require(page.text_content("#progress") == "0 / 256", "first bit")
    page.click("#whole")
    page.locator("#pixel").press("ArrowRight")
    page.locator("#desired").press("ArrowDown")
    require(page.is_disabled("#filter") and page.text_content("#pos") == "76", "bad curve accepted")
    page.click("#reset")
    require(page.is_enabled("#filter"), "reset")
    tasks = [(original/"response.u8").read_bytes(), *(direct.literal(k)[1] for k in direct.CASES)]
    n = 0
    for i, y in enumerate(tasks):
        page.select_option("#preset", str(i))
        request = download(page, "request", "response.u8")
        require(request == y, "wrong requested bytes")
        run = subprocess.run([generator], input=y, capture_output=True, timeout=10, env={})
        if run.returncode == 2:
            require(not run.stdout and page.is_disabled("#filter"), "unexpected output on refusal")
        else:
            require(run.returncode == 0, "generator error")
            image = download(page, "filter", "filter-x86_64")
            require(image == run.stdout and raster.lift(image)[2] == y, "different filter")
            filter_path.write_bytes(image)
            filter_path.chmod(0o700)
            proof.verify_process(filter_path, y)
            n += 1
    for w in (1280, 1024, 836, 835, 760, 571, 570, 460, 370, 320):
        page.set_viewport_size({"width": w, "height": 910})
        require(page.evaluate("document.documentElement.scrollWidth") == w, "page overflow")
    require(page.is_hidden("#error"), "visible error")
    print(len(tasks), "presets,", n, "native filters,", len(tasks)-n, "refusals, ten widths", flush=True)


def parity(page):
    cases = list(split()[1])
    digest, accepted = sha256(), 0
    for offset in range(0, len(cases), 128):
        batch = cases[offset:offset+128]
        result = page.evaluate("""input => input.map(t => {
          const p = brain.write(Uint8Array.from(atob(t), c=>c.charCodeAt(0)));
          return p.image === null ? null : btoa(String.fromCharCode(...p.image));
        })""", [b64encode(y).decode() for y in batch])
        for i, (item, y) in enumerate(zip(result, batch, strict=True), offset):
            proc = subprocess.run([brain.PROGRAM], input=y, capture_output=True, timeout=15, env={})
            if item is None:
                require(proc.returncode == 2 and not proc.stdout, f"wrong refusal {i}")
            else:
                raw = b64decode(item, validate=True)
                require(proc.returncode == 0 and proc.stdout == raw and raster.lift(raw)[2] == y,
                        f"wrong ELF {i}")
                accepted += 1
            digest.update(y+sha256(proc.stdout).digest())
        if (offset+len(batch)) % 2560 == 0:
            print(offset+len(batch), "browser/native matches", flush=True)
    require(len(cases) == 15210 and accepted == 6129, "different acceptance count")
    print(len(cases), "decisions,", accepted, "ELF files,", digest.hexdigest(), flush=True)


def run(path, full):
    page = path.read_bytes()
    require(page == build(), "unrecognized offline page")
    failures = []
    with TemporaryDirectory() as tmp, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        tab = browser.new_page(offline=True, viewport={"width": 1280, "height": 940})
        tab.on("pageerror", lambda e: failures.append(str(e)))
        tab.on("request", lambda r: failures.append(r.url))
        tab.set_content(page.decode())
        interactive(tab, Path(tmp))
        if full:
            parity(tab)
        browser.close()
        require(not failures, str(failures))
        print("No requests or page errors.")


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--path", type=Path, default=HERE/"Bit-Writer.html")
    cli.add_argument("--full", action="store_true")
    run(**vars(cli.parse_args()))
