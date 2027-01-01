"""Compare the offline archive maker with the native fused writer, without networking."""

from argparse import ArgumentParser
from base64 import b64decode
from hashlib import sha256
import json
import shutil

from playwright.sync_api import sync_playwright

from wordpage import BATCH, HERE, build
from check_words import download
import validate_batch as study
from validate_batch import child, WRITER, require


def controls(p):
    p.click("#collection > summary")
    require(download(p,"batchWriter","proof-batch") == WRITER.read_bytes(), "different writer")
    require(p.text_content("#batchDigest") == sha256(WRITER.read_bytes()).hexdigest(), "wrong digest")
    require(download(p,"list","prompts.txt") == (BATCH/"example.txt").read_bytes(), "example prompts")
    require(download(p,"tar","filters.tar") == (BATCH/"example.tar").read_bytes(), "example files")
    p.click("#insert")
    require(p.text_content("#batchStatus").startswith("5 programs"), "prompt not added")
    p.click("#empty")
    require(p.is_disabled("#list") and p.is_disabled("#tar"), "empty archive")
    p.fill("#prompt","add 0")
    require(p.is_disabled("#insert"), "invalid insertion")
    p.fill("#prompt","halve\nthen add 37")
    p.click("#insert")
    require(p.input_value("#prompts") == "halve then add 37\n", "multiline insertion")
    require(p.text_content("#batchStatus").startswith("1 program "), "one prompt")
    p.click("#restore")
    for line, text in ((2,"double\n\nhalve"),(1,"add 0"),(256,"halve\n"*255+"op"),
                       (1,"invert"+" "*506),(2,"half\nadd 7.5")):
        p.fill("#prompts",text)
        require(p.is_disabled("#list") and p.is_disabled("#tar") and
                p.text_content("#batchInfo").startswith(f"Line {line}."),"bad line not identified")
    p.fill("#prompts","invert\n"*257)
    require(p.is_disabled("#tar"),"accepted too many programs")
    prompts = ("add 37 then invert\n"*256)
    p.fill("#prompts",prompts)
    require(p.is_disabled("#insert") and download(p,"tar","filters.tar") ==
            child(WRITER,prompts.encode())[1], "wrong full archive")
    p.click("#restore")
    for width in (1280, 1024, 971, 970, 826, 825, 650, 521, 520, 360, 320):
        p.set_viewport_size({"width":width,"height":960})
        require(p.evaluate("document.documentElement.scrollWidth") == width,"overflow")
    print("Examples, downloads, first and final errors, 256 members and 11 widths passed.",flush=True)


def parity(p):
    expected = json.loads(study.RESULT.read_bytes())
    for key,iterator in (("earlier",study.prior()), ("additional",study.new())):
        aggregate = sha256()
        count = 0
        for group in study.chunks(iterator):
            request = b"\n".join(prompt for prompt,_ in group)+b"\n"
            result = p.evaluate("""s=>{
                const arr=batches.write(s).bytes;
                let b='';
                for(let i=0;i<arr.length;i+=4096)b+=String.fromCharCode(...arr.subarray(i,i+4096));
                return btoa(b)
            }""",request.decode())
            output = b64decode(result,validate=True)
            require(child(WRITER,request) == (0,output), "native archive differs")
            aggregate.update(sha256(request).digest()+sha256(output).digest())
            count += len(group)
        require(aggregate.hexdigest() == expected["groups"][key]["ordered_sha256"],"unexpected records")
        print(key, count, "matching programs",aggregate.hexdigest(),flush=True)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--full",action="store_true")
    args = cli.parse_args()
    page = (HERE/"Word-Writer.html").read_bytes()
    require(build() == page,"different browser file")
    errors = []
    with sync_playwright() as api:
        browser = api.chromium.launch(executable_path=shutil.which("chromium"))
        p = browser.new_page(offline=True,viewport={"width":1200,"height":1024})
        p.on("request",lambda q: errors.append(q.url))
        p.on("pageerror",lambda e: errors.append(str(e)))
        p.set_content(page.decode())
        controls(p)
        if args.full:
            parity(p)
        browser.close()
    require(not errors,str(errors))
    print("No requests or page errors.")
