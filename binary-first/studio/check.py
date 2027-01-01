"""Exercise the actual offline page with Chromium and verify the bytes it offers."""

import argparse
from hashlib import sha256
from pathlib import Path
import platform
import shutil
import subprocess
import tempfile
import zlib

from playwright.sync_api import sync_playwright

from build import HERE, LAB, build, encode, pixels, portable, raster
from pixels import DOMAIN, recipe, require, table


PRESETS = {
    "High contrast": table(recipe("minus32", "double", "clear2", "minus4")),
    "Soft light": table(recipe("half", "plus64")),
    "Negative": table(recipe("invert")),
    "Posterize": table(recipe("clear6", "fill4")),
    "Solarize": bytes(2*min(i, 255-i) for i in DOMAIN),
}


def ready(page):
    page.wait_for_selector("#download:enabled")
    require(page.locator("#error").is_hidden(), "Page failed")


def download(page, button, name):
    ready(page)
    with page.expect_download() as action:
        # Match the interaction cadence of the bit and word editor tests.
        # A burst of 22 instantaneous clicks can lose a Chromium download event.
        page.click(button, delay=210)
    require(action.value.suggested_filename == name, "Wrong download name")
    return action.value.path().read_bytes()


def inspect(page, arch, expected, folder, ports):
    """Recognize each downloaded ELF byte-for-byte before any process runs."""
    name = "proof-"+arch
    image = download(page, "#download", name)
    curve = portable.behavior(image)
    require(expected is None or expected == curve, "Unexpected download response")
    if arch == "x86_64":
        kind, _, _ = raster.lift(image)
        require((kind == "lookup") == ("Read-only" in page.inner_text("#method")), "Backend label")
        require(page.text_content("#source") == raster.c_source(image), "Wrong C code")
        if expected in PRESETS.values():
            require((kind == "lookup") == (expected == PRESETS["Solarize"]), "Missed preset")
    else:
        require(image == portable.emit(arch, curve), "Architecture mismatch")
        require(page.text_content("#source") == raster.c_source(raster.lookup(curve)), "Table C code")
    sample = zlib.decompress((LAB/"results/channel.zlib").read_bytes())
    require(download(page, "#expected", "expected.gray") == sample.translate(curve), "Wrong output file")
    if arch == "x86_64" or ports:
        cmd = [] if arch == "x86_64" else ["qemu-"+arch]
        target = folder/name
        target.write_bytes(image)
        target.chmod(0o700)
        data = DOMAIN + sample + bytes(reversed(DOMAIN))
        res = subprocess.run([*cmd, target], input=data, capture_output=True, check=True, timeout=20)
        require(res.stdout == data.translate(curve) and not res.stderr, "Downloaded ELF execution")
    return curve


def browser_checks(page, folder, ports):
    require(platform.machine() == "x86_64" and platform.system() == "Linux", "Needs Linux x86-64")
    ready(page)
    require(page.inner_text("#n-model") == "4" and page.inner_text("#n-rule") == "907", "Initial order")
    require(download(page, "#input", "sample.gray") ==
            zlib.decompress((LAB/"results/channel.zlib").read_bytes()), "Sample bytes")
    photo = "document.querySelector('#sample').toDataURL()"
    before = page.evaluate(photo)
    page.click("#original")
    require(page.evaluate(photo) != before, "Input view unchanged")
    page.click("#original")
    require(page.evaluate(photo) == before, "Cannot restore preview")
    labels = list(PRESETS)
    for preset in labels:
        page.locator("#presets button").nth(labels.index(preset)).click()
        inspect(page, "x86_64", PRESETS[preset], folder, ports)
    for arch in ("aarch64", "riscv64"):
        page.select_option("#arch", arch)
        inspect(page, arch, PRESETS["Solarize"], folder, ports)
    page.select_option("#arch", "x86_64")
    page.click("#reset")
    inspect(page, "x86_64", DOMAIN, folder, ports)
    page.focus("#curve")
    page.keyboard.press("ArrowLeft")
    page.keyboard.press("ArrowUp")
    changed = bytearray(DOMAIN)
    changed[127] += 1
    inspect(page, "x86_64", bytes(changed), folder, ports)
    r = page.locator("#curve").bounding_box()
    page.mouse.move(r["x"]+10, r["y"]+10)
    page.mouse.down()
    page.mouse.move(r["x"]+r["width"]-10, r["y"]+r["height"]-10, steps=8)
    page.mouse.up()
    drawn = inspect(page, "x86_64", None, folder, ports)
    require(drawn[40] > 200 and drawn[215] < 55, "Interpolation failure")
    page.locator("summary").first.click()
    code = download(page, "#save-c", "pixel.c")
    require(code == page.text_content("#source").encode(), "Source download")
    for w in (1280, 981, 961, 960, 768, 661, 660, 480, 375, 320):
        page.set_viewport_size({"width": w, "height": 910})
        require(page.evaluate("document.documentElement.scrollWidth") == w, f"Overflow at {w}px")
    print("Checked 10 downloads, preview, presets, targets, keyboard, drawing, C and 10 viewport sizes.")
    print("Native process runs", 8, "emulated", 2 if ports else 0)


def parity(page):
    # Check all exact x86-64 choices and both comparison counts against the Python solver.
    import backward
    import learn
    targets = list(pixels.split()[1])
    scores = learn.predict(learn.load()[0], targets)
    page.evaluate("window.testEngine = proofEngine(data)")
    digest = sha256()
    for start in range(0, len(targets), 128):
        chunk = targets[start:start+128]
        rows = page.evaluate("""targets => targets.map(values => {
          const {found, normal, image} = window.testEngine.emit(Uint8Array.from(values), "x86_64");
          return [found.tests, normal.tests, btoa(String.fromCharCode(...image))];
        })""", [list(t) for t in chunk])
        require(len(rows) == len(chunk), "Truncated response")
        for i, (row, target) in enumerate(zip(rows, chunk), start):
            seq, _, a = backward.index().solve(target, scores[i])
            _, _, b = backward.index().solve(target)
            raw = raster.scalar(seq)
            require(row == [a, b, encode(raw)], f"Different solver decision at {i}")
            digest.update(raw)
    print("Agreed on every x86-64 byte and candidate count for", len(targets), "tasks", digest.hexdigest())


def run(path, full, ports):
    raw = path.read_bytes()
    require(raw == build(), "Unrecognized offline page")
    failures = []
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page(viewport={"width": 1280, "height": 910}, offline=True)
        page.on("pageerror", lambda e: failures.append(str(e)))
        page.on("request", lambda r: failures.append(r.url))
        page.set_content(raw.decode())
        browser_checks(page, Path(tmp), ports)
        if full:
            parity(page)
        require(not failures, str(failures))
        print("Passed offline with no requests or page errors in Chromium", browser.version)
        browser.close()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--path", type=Path, default=HERE/"Proof-Studio.html")
    cli.add_argument("--full", action="store_true", help="Match the Python solver on the full test set")
    cli.add_argument("--ports", action="store_true", help="Execute the two foreign exports with QEMU")
    run(**vars(cli.parse_args()))
