#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the real file-based CLI, including ambiguous and conflicting input."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BUILDS = ROOT / "builds"


def check(page, wide):
    def ask(*args, reject=None):
        result = subprocess.run(["node", ROOT / "ask.js", "--html", page, *args],
                                check=False, capture_output=True, text=True)
        if reject:
            if result.returncode != 1 or reject not in result.stderr or result.stdout:
                raise AssertionError((args, result.returncode, result.stderr[:500], result.stdout[:200]))
        elif result.returncode:
            raise AssertionError((args, result.stderr[:500]))
        return result.stdout

    module = BUILDS / "base/modules/net/ipv4/netfilter/iptable_nat.ko"
    base = BUILDS / "base/bzImage"
    stack = BUILDS / "stack/bzImage"
    source = "fs/seq_file.c"
    shared = json.loads(ask("--binary", module, "--json"))["evidence"]
    matches = {r["id"] for r in shared["matches"]}
    assert shared["status"] == "shared" and {"base", "stack"} <= matches
    assert shared["next"]["part"] == "bzImage" and shared["next"]["expected"] == 1
    prompt = "Where is start_kernel?"
    answer = json.loads(ask("--binary", base, "--binary", module, "--json", prompt))
    assert answer["build"] == "base" and answer["identity"]["id"] == "base"
    assert len(answer["identity"]["artifacts"]) == 2 and "init/main.c" in json.dumps(answer)
    ask("--binary", stack, "--binary", base, "--json", prompt, reject="No recorded build")
    ask("--binary", base, "--binary", __file__, "--json", prompt, reject="Unknown SHA-256")
    ask("--binary", base, "--build", "stack", "--json", prompt, reject="does not match")
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "recovered.c"
        args = ("--extract", source, "--output", out)
        ask("--binary", module, *args, reject="Shared artifact")
        assert not out.exists()
        shared_args=("--binary",module,"--shared-source")
        same=json.loads(ask(*shared_args,"--json"))
        assert set(same["candidates"])==matches
        net="net/ipv4/netfilter/iptable_nat.c"
        evidence=next(r for r in same["files"] if r["path"]==net)
        assert evidence["via"]==[hashlib.sha256(module.read_bytes()).hexdigest()]
        ask(*shared_args,*args,reject="No single verified source")
        ask(*shared_args,"--build","stack","--json",reject="Leave the build unspecified")
        ask(*shared_args,"--binary",__file__,"--json",reject="matching set")
        assert not out.exists()
        recovered=Path(tmp)/"network.c"
        ask(*shared_args,"--extract",net,"--output",recovered)
        ask(*shared_args,"--extract",net,"--output",recovered,reject="EEXIST")
        assert hashlib.sha256(recovered.read_bytes()).hexdigest()==evidence["sha256"]
        ask("--binary", module, "--binary", stack, *args)
        assert out.read_bytes() == (BUILDS / "stack/source" / source).read_bytes()
        pair=("--before",base,"--after",stack)
        report=json.loads(ask(*pair,"--json"))
        assert report["before"]["candidates"]==["base"] and report["after"]["candidates"]==["stack"]
        assert report["identical"]>3000
        assert {r["path"] for r in report["changed"]}=={"fs/seq_file.c","net/ipv4/proc.c","fs/proc/task_mmu.c"}
        output=Path(tmp)/"both"
        args=(*pair,"--extract",source,"--output",output)
        ask(*args)
        evidence=json.loads((output/"evidence.json").read_text())
        assert evidence["report"]==report and evidence["file"]["path"]==source
        for side in ("before","after"):
            data=(output/evidence["files"][side]).read_bytes()
            assert hashlib.sha256(data).hexdigest()==evidence["file"][side]
        assert (output/"after.c").read_bytes()==out.read_bytes()
        ask(*args,reject="EEXIST")
        ask("--before",base,"--after",base,"--extract",source,"--output",output,reject="two distinct")
        ask("--before",base,"--after",__file__,"--json",reject="matching set")
        if wide:
            common = BUILDS / "zpages/bzImage"
            path = "drivers/block/zram/zram.ko"
            edited = "drivers/block/zram/zram_drv.c"
            item = json.loads(ask("--binary", common, "--json"))["evidence"]
            assert item["status"] == "shared" and item["next"]["part"] == path
            assert {r["id"] for r in item["matches"]} == {"broadbase", "zpages"}
            assert item["next"]["expected"] == 1 and item["next"]["worst"] == 1
            out2 = Path(tmp) / "zram_drv.c"
            ask("--binary", common, "--binary", BUILDS / "zpages/modules" / path,
                "--extract", edited, "--output", out2)
            assert out2.read_bytes() == (BUILDS / "zpages/source" / edited).read_bytes()
            if (BUILDS / "joint/build.json").is_file():
                optimized = BUILDS / "broadopt/bzImage"
                boot = json.loads(ask("--binary", optimized, "--json"))["evidence"]
                assert {r["id"] for r in boot["matches"]} == {"broadopt","joint"}
                assert boot["next"]["part"] == path
                for key, driver in (("broadopt", "broadbase"), ("joint", "zpages")):
                    picked=json.loads(ask("--binary",optimized,"--binary",BUILDS / driver / "modules" / path,"--json","Where is start_kernel?"))
                    assert picked["identity"]["id"]==key and picked["build"]==key
                source=Path(tmp)/"joined-zram.c"
                ask("--binary",optimized,"--binary",BUILDS / "zpages/modules" / path,"--extract",edited,"--output",source)
                assert source.read_bytes()==out2.read_bytes()
                old=BUILDS / "broadbase/modules" / path
                new=BUILDS / "zpages/modules" / path
                original=hashlib.sha256(old.read_bytes()).hexdigest()
                modified=hashlib.sha256(new.read_bytes()).hexdigest()
                modules=("--before",old,"--after",new)
                summary=json.loads(ask(*modules,"--json"))
                assert len(summary["before"]["candidates"])>1 and len(summary["after"]["candidates"])>1
                assert not summary["panels"] and len(summary["changed"])==1
                change=summary["changed"][0]
                assert change["path"]==edited and change["viaBefore"]==[original] and change["viaAfter"]==[modified]
                reverse=json.loads(ask("--before",new,"--after",old,"--json"))
                assert reverse["before"]==summary["after"] and reverse["after"]==summary["before"]
                assert reverse["beforeOnly"]==summary["afterOnly"] and reverse["afterOnly"]==summary["beforeOnly"]
                assert reverse["changed"][0]["after"]==change["before"] and reverse["changed"][0]["before"]==change["after"]
                assert not reverse["panels"] and reverse["identical"]==summary["identical"]
                dest=Path(tmp)/"zram"
                ask(*modules,"--extract",edited,"--output",dest)
                assert (dest/"after.c").read_bytes()==out2.read_bytes()
                assert hashlib.sha256((dest/"before.c").read_bytes()).hexdigest()==change["before"]
                assert json.loads((dest/"evidence.json").read_text())["report"]==summary
                merged=("--before",common,"--after",optimized,*modules)
                full=json.loads(ask(*merged,"--json"))
                assert full["before"]["candidates"]==["broadbase"] and full["after"]["candidates"]==["joint"]
                assert {r["path"] for r in full["changed"]}=={edited,"fs/seq_file.c","net/ipv4/proc.c","fs/proc/task_mmu.c"}
                assert change==next(r for r in full["changed"] if r["path"]==edited)
                bad=Path(tmp)/"bad"
                ask(*merged,"--before",new,"--extract",edited,"--output",bad,reject="matching set")
                ask(*merged,"--after",old,"--extract",edited,"--output",bad,reject="matching set")
                ask(*modules,"--extract","fs/seq_file.c","--output",bad,reject="two distinct")
                assert not bad.exists()
                target=Path(tmp)/"comparison.json"
                ask(*merged,"--json","--output",target)
                assert json.loads(target.read_text())==full
                ask(*merged,"--json","--output",target,reject="EEXIST")
            ask("--binary", common, "--binary", BUILDS / "broadbase/modules" / path,
                "--build", "zpages", "--json", prompt, reject="does not match")
    print(json.dumps(dict(shared=len(matches), unique=answer["build"], edited_source=True,
                          conflicting_rejected=True, unknown_rejected=True, module_only=wide)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("page", type=Path)
    parser.add_argument("--wide", action="store_true")
    options = parser.parse_args()
    check(options.page, options.wide)
