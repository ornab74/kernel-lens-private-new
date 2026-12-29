#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Make and test a small, offline subset with two genuinely shared artifacts."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile

from bundle import STAMP
from learn import ledger
from surface import ROOT, digest, load_gz, read

BASE="Kernel-Lens/"
DRIVER="drivers/block/zram/zram.ko"
CFILE="drivers/block/zram/zram_drv.c"
NET="net/ipv4/netfilter/iptable_nat.ko"
NET_SOURCE="net/ipv4/netfilter/iptable_nat.c"
PAGE="Kernel-Lens-Compact.html"

INTRO="""# Kernel Lens for Linux 6.12.123

Extract the folder before opening files. Start with **Workload-Results.html** to compare guest instruction counts. Lower counts do not establish a native speedup. Open **Kernel-Lens-Compact.html** in a desktop browser to ask about a binary, source, workload or forecast. Both pages run locally.

## Match a real binary

The examples are lab files for local identification. There is no need to load a module or boot a kernel. In the explorer choose **Identify binary**, then select `examples/iptable_nat.ko`. Several builds share this module. Use **Add a matching file** and choose `examples/stack.bzImage`. This selects the reporting changes. Ask `Where is start_kernel?` or `Show fs/seq_file.c`.

Try `Show review order for build armbase`. The queue was chosen before showing the verified answers. Inspect a mistake to see the file that the model proposed and the corresponding source location from the compiler.

## Run the same queries from a terminal

Node.js 24 works without installing any dependencies. Run these commands inside this folder. The file returned by `--extract` must have a new output name.

```sh
node ask.js --list
node ask.js --binary examples/iptable_nat.ko --json
node ask.js --binary examples/stack.bzImage --binary examples/iptable_nat.ko 'Where is start_kernel?'
node ask.js --binary examples/stack.bzImage --extract fs/seq_file.c --output changed-seq.c
node ask.js --build tuned 'Show PostgreSQL commits'
node ask.js --build armbase 'Show review order 5%'
```

"""
def shared_intro(examples):
    commands=[]
    for arch,d in examples.items():
        commands.append(f'node ask.js --binary {d["file"]} --shared-source --extract {NET_SOURCE} --output {arch}.c')
        if arch!="x86_64":
            commands.append("cmp x86_64.c "+arch+".c")
    return """## Recover the source shared by several builds

In the explorer, identify `examples/iptable_nat.ko` and choose **View shared sources**. You can save a verified file or download the paths and SHA-256 evidence without selecting one of the builds. A file qualifies only if the same supplied binary has an entry mapped there in every matching build and the recorded source bytes all agree.

Try the equivalent from the terminal. Each example uses a separate module. The module hashes change across architectures while the C source stays the same. Run these lines from the extracted folder on Linux.

```sh
node ask.js --binary examples/iptable_nat.ko --shared-source --json
"""+("\n".join(commands))+"""
```

This confirms the recorded source file only. Compiler settings, generated code and measurements can still differ.

"""


WIDE="""## When the boot image stays the same

Try `Show review order for build broadbase` to see how well the earlier model identified errors among the newly compiled modules. Use `Show IOMMU diagnostics` for the coverage controls.

Choose `examples/shared.bzImage` on its own. The identical image accompanies both an original and an edited driver. The tool recommends the smallest expected set of remaining matches. Here the zram module separates the two builds. Supply the boot image and one of the two zram modules together. Ask `What changed in zram?` and `Show drivers/block/zram/zram_drv.c`.

```sh
node ask.js --binary examples/shared.bzImage --json
node ask.js --binary examples/shared.bzImage --binary examples/original/zram.ko --extract drivers/block/zram/zram_drv.c --output original.c
node ask.js --binary examples/shared.bzImage --binary examples/edited/zram.ko --extract drivers/block/zram/zram_drv.c --output edited.c
node ask.js --build zpages 'zram mounted'
node ask.js --build zpages 'zram native'
diff -u original.c edited.c
```

The two files should differ. An inconsistent set of inputs gets no assignment. The current file matches are limited to the included builds. The model cannot recover missing source from an arbitrary unknown executable.

"""
TOGETHER="""## Testing the combined changes

A single edited driver now belongs to two kernels. With only the driver the best next file to check is the boot image. Pair `examples/optimized.bzImage` with the original module to identify `broadopt`, or with the edited module to identify `joint`. Open `Workload-Results.html` and choose **Both changes** to compare the four systems.

```sh
node ask.js --binary examples/edited/zram.ko --json
node ask.js --binary examples/optimized.bzImage --binary examples/edited/zram.ko 'joint results'
node ask.js --binary examples/optimized.bzImage --binary examples/edited/zram.ko 'joint results zd_sql'
```

### Recover the changes directly from two sets of binaries

Open **Source → Compare two binaries**. Choose the original and edited zram modules as **Before** and **After**. The explorer can verify the change in `zram_drv.c` even though each driver matches several kernels. Add the corresponding images by selecting both files together for each side, or run these commands from this folder.

```sh
node ask.js --before examples/original/zram.ko --after examples/edited/zram.ko --extract drivers/block/zram/zram_drv.c --output zram-example
node ask.js --before examples/shared.bzImage --before examples/original/zram.ko --after examples/optimized.bzImage --after examples/edited/zram.ko --json
diff -u zram-example/before.c zram-example/after.c
```

Expect one driver change from the modules and four changed source files from the complete pairs. The new directory also includes `evidence.json` with the input and source hashes. The last command returns status 1 for the expected difference. A path that appears on only one side may lack a mapping on the other. Any measured costs refer to the whole build.

The source changes are in `inputs/joint.patch`. Reproducing the optimized image also needs the compiler data in the complete lab. See the methods and the per-variant checks there.

"""
END="""## Source and verification

All edited C files and both versions of the examples are embedded. For other source files, attach the companion `linux-6.12.123.tar.gz` or `Kernel-Lens-Systems-complete.zip` in the Source tab. For the CLI, put the release tarball beside `ask.js` or use `--archive`. These files are available alongside this download. The full ZIP includes the corresponding kernel source, build scripts, compiler options, workload implementation, original logs and methods. Exact configurations and patches for the examples are in `inputs/` here. Use a fresh upstream tree per patch.

The accompanying journal identifies the tested files and corresponding source records. To check the extracted folder on Linux, run `sha256sum --quiet -c SHA256SUMS`. See `COPYING`, `GPL-2.0` and `LICENSES/` for license details.
"""


FORMATTER="""
## Compare two running kernels with a single source difference

Use `examples/stack.bzImage` and `examples/reportpair.bzImage` as before and after. Both builds have the same network and memory reporting edits. Only the decimal formatter changes.

```sh
node ask.js --before examples/stack.bzImage --after examples/reportpair.bzImage --json
node ask.js --before examples/stack.bzImage --after examples/reportpair.bzImage --extract fs/seq_file.c --output counter-example
diff -u counter-example/before.c counter-example/after.c
node ask.js 'Show formatter transfer'
node ask.js 'Show formatter transfer redis'
node ask.js 'Compare substitution redis'
```

The `counter-example` directory includes the exact source on both sides and a record of the hashes used to select it. The comparison reports paired costs when both binaries identify a unique build. In `results/formatter-kernel-jobs.csv` each workload has a prediction made before the full test and a measured response. The raw table includes the control interval for every guest. Negative percentages indicate fewer guest instructions. The native CPU experiment in `results/formatter-samples.csv` instead times only the isolated conversion helper.

"""

CONFIDENCE="""## Check the model against the compiler

Ask `Show first appearances armplus`, then open one of the predictions. Read the chosen location and the compiler’s label together. Ask `Show confidence audit` to compare three ways to estimate how often the model is right. All three score the same choices. Lower Brier scores are better.

`Show confidence audit armplus` replays the data used to develop the scoring rules. `Show confidence audit rvbase` is the new architecture test when RISC-V is present. Each row opens the first planned check for that method when a compiler answer exists. A high score never replaces a verified source label.

The CSV in `results/entry-confidence.csv` includes every proposal, even those without a compiler answer. Scores run from zero to one. The last column is 1 for an exact file and line, 0 for a miss and blank for an unavailable label. The JSON file summarizes errors, sample sizes and the review budget.

"""

MIX="""## Inspect the next experiment

Use `examples/fieldmix.bzImage` and `examples/iptable_nat.ko` together. Ask `Show mixed formatter` to see how measurements of two earlier edits informed the choice in `fs/seq_file.c`. Open `Show mixed formatter smaps` for a single workload. The patch is in `inputs/fieldmix.patch`. Results for each job and the underlying guest counts are in `results/fieldmix-jobs.csv` and `results/fieldmix-counts.csv`.

"""

def inventory(page,wide,root=ROOT):
    records=ledger(root)
    ledger_ids={r["build"]:r["hash"] for r in records}
    inputs={n:root/n for n in ("ask.js","app/engine.js","app/release.js",
              "Workload-Results.html","COPYING","GPL-2.0","results/source-review.csv")}
    for p in (root/"LICENSES").rglob("*"):
        if p.is_file():
            inputs[str(p.relative_to(root))]=p
    inputs[PAGE]=page
    builds=root/"builds"
    inputs["examples/iptable_nat.ko"]=builds/"base/modules"/NET
    inputs["examples/stack.bzImage"]=builds/"stack/bzImage"
    inputs["inputs/stack.patch"]=root/"patches/stack.patch"
    inputs["inputs/linux.config"]=root/"config/linux.config"
    keys=["base","stack"]
    if "reportpair" in ledger_ids and (root/"results/formatter-kernel.json").is_file():
        from formatter_panel import export as verify_formatter
        verify_formatter(root,check=True)
        inputs["examples/reportpair.bzImage"]=builds/"reportpair/bzImage"
        inputs["inputs/reportpair.patch"]=root/"review/linux-6.12.123-reportpair.patch"
        for filename in ("formatter-kernel-jobs.csv","formatter-kernel-blocks.csv","formatter-samples.csv"):
            inputs["results/"+filename]=root/"results"/filename
        keys.append("reportpair")
    confidence=(root/"models/entry-confidence/plan.json").is_file()
    if confidence:
        from confidence_panel import export as check_confidence
        check_confidence(root,records,check=True)
        for filename in ("entry-confidence.csv","entry-confidence.json","first-lines.csv"):
            inputs["results/"+filename]=root/"results"/filename
    if "fieldmix" in ledger_ids:
        inputs["examples/fieldmix.bzImage"]=builds/"fieldmix/bzImage"
        inputs["inputs/fieldmix.patch"]=root/"review/linux-6.12.123-fieldmix.patch"
        for filename in ("fieldmix-jobs.csv","fieldmix-counts.csv"):
            inputs["results/"+filename]=root/"results"/filename
        keys.append("fieldmix")
    if wide:
        inputs.update({"examples/shared.bzImage":builds/"broadbase/bzImage",
                       "examples/original/zram.ko":builds/"broadbase/modules"/DRIVER,
                       "examples/edited/zram.ko":builds/"zpages/modules"/DRIVER,
                       "inputs/zpages.patch":root/"patches/zpages.patch",
                       "inputs/broad.config":root/"config/broad.config"})
        keys+=["broadbase","zpages"]
        if "joint" in ledger_ids:
            inputs.update({"examples/optimized.bzImage":builds/"broadopt/bzImage",
                           "inputs/joint.patch":root/"review/linux-6.12.123-joint.patch"})
            keys+=["broadopt","joint"]
            for filename in ("wide-workloads.csv","wide-workload-pairs.csv"):
                inputs["results/"+filename]=root/"results"/filename
    examples={}
    arm="armplus" if "armplus" in ledger_ids else "armbase"
    for arch,k in (("x86_64","base"),("arm64",arm),("riscv64","rvbase")):
        if k not in ledger_ids:
            continue
        meta=read(builds/k/"build.json")
        if meta.get("arch","x86_64")!=arch:
            raise ValueError("wrong example architecture")
        name="examples/"+("" if arch=="x86_64" else arch+"/")+"iptable_nat.ko"
        inputs[name]=builds/k/"modules"/NET
        examples[arch]=dict(build=k,ledger=ledger_ids[k],file=name,sha256=meta["modules"][NET]["sha256"],
                            path=NET_SOURCE,source_sha256=load_gz(builds/k/"index.json.gz")["sources"][NET_SOURCE])
    if (len({d["sha256"] for d in examples.values()})!=len(examples) or
            len({d["source_sha256"] for d in examples.values()})!=1):
        raise ValueError("expected different binaries from the same network source")
    journal={"shared_sources":examples}
    for k in keys:
        m=read(builds/k/"build.json")
        mod=DRIVER if k in ("broadbase","zpages","broadopt","joint") else NET
        src=CFILE if mod==DRIVER else "fs/seq_file.c"
        journal[k]=dict(ledger=ledger_ids[k],image=m["image"],module=mod,
                        binary=m["modules"][mod]["sha256"],source=src,
                        source_sha256=load_gz(builds/k/"index.json.gz")["sources"][src])
    if journal["base"]["binary"]!=journal["stack"]["binary"]:
        raise ValueError("expected a shared network module")
    if wide and (journal["broadbase"]["image"]!=journal["zpages"]["image"] or
                 journal["broadbase"]["binary"]==journal["zpages"]["binary"]):
        raise ValueError("expected a shared boot image and a changed driver")
    journal["head"]=records[-1]["hash"]
    guide=INTRO+shared_intro(examples)+(CONFIDENCE if confidence else "")
    guide+=(FORMATTER if "reportpair" in keys else "")+(MIX if "fieldmix" in keys else "")
    data={"README.md":(guide+(WIDE if wide else "")+(TOGETHER if "joint" in keys else "")+END).encode(),
          "journal.json":(json.dumps(journal,sort_keys=True,indent=2)+"\n").encode()}
    return inputs,data


def check(folder,wide):
    def node(*args):
        return subprocess.check_output(["node","ask.js",*args],cwd=folder,text=True)
    journal=read(folder/"journal.json")
    mod="examples/iptable_nat.ko"
    doc=json.loads(node("--binary",mod,"--json"))["evidence"]
    if doc["status"]!="shared" or doc["next"]["part"]!="bzImage":
        raise ValueError("network example lost its discriminating image")
    for arch,d in journal["shared_sources"].items():
        args=["--binary",d["file"],"--shared-source"]
        proof=json.loads(node(*args,"--json"))
        if proof["hashes"]!=[d["sha256"]] or d["build"] not in proof["candidates"]:
            raise ValueError("missing source context for "+arch)
        row=next(f for f in proof["files"] if f["path"]==d["path"])
        target=arch+".c"
        node(*args,"--extract",d["path"],"--output",target)
        if digest(folder/target)!=d["source_sha256"] or row["sha256"]!=d["source_sha256"]:
            raise ValueError("shared source verification failed for "+arch)
        print("Verified",arch,len(proof["candidates"]),"contexts for",d["path"],flush=True)
    trials=[("stack","examples/stack.bzImage",mod)]
    if "fieldmix" in journal:
        trials.append(("fieldmix","examples/fieldmix.bzImage",mod))
    summary=folder/"results/entry-confidence.json"
    if summary.is_file():
        for key,report in read(summary)["builds"].items():
            reply=json.loads(node("--json","Show confidence audit "+key))
            links=[r["ask"] for r in reply["rows"] if r.get("ask","").startswith("First entry for ")]
            expected=sum(x["review"]["first"] is not None and x["review"]["first"]["exact"] is not None
                         for x in report["methods"].values())
            if reply["kind"]!="confidenceAudit" or len(links)!=expected:
                raise ValueError("incomplete confidence links "+key)
            if links:
                check=json.loads(node("--json",links[0]))["record"]
                if not check[12] or check[13]<=0:
                    raise ValueError("missing compiler label")
            print("Verified confidence audit",key,expected,"links",flush=True)
    if "reportpair" in journal:
        new="examples/reportpair.bzImage"
        trials.append(("reportpair",new,mod))
        pair=["--before","examples/stack.bzImage","--after",new]
        node(*pair,"--extract","fs/seq_file.c","--output","counter-example")
        out=folder/"counter-example"
        evidence=read(out/"evidence.json")
        report=evidence["report"]
        if (report["before"]["candidates"]!=["stack"] or report["after"]["candidates"]!=["reportpair"]
                or [r["path"] for r in report["changed"]]!=["fs/seq_file.c"]
                or [r["panel"] for r in report["panels"]]!=["substitution"]):
            raise ValueError("expected the matched formatter substitution")
        for side,key in (("before","stack"),("after","reportpair")):
            if digest(out/(side+".c"))!=journal[key]["source_sha256"]:
                raise ValueError("wrong formatter bytes on "+side)
        print("Verified the two formatter sources and their measured comparison",flush=True)
    if wide:
        image="examples/shared.bzImage"
        doc=json.loads(node("--binary",image,"--json"))["evidence"]
        if doc["status"]!="shared" or doc["next"]["part"]!=DRIVER:
            raise ValueError("shared kernel did not suggest zram")
        trials+=[("broadbase",image,"examples/original/zram.ko"),
                 ("zpages",image,"examples/edited/zram.ko")]
        if "joint" in journal:
            optimized="examples/optimized.bzImage"
            doc=json.loads(node("--binary","examples/edited/zram.ko","--json"))["evidence"]
            if doc["status"]!="shared" or doc["next"]["part"]!="bzImage":
                raise ValueError("ambiguous module did not suggest the boot file")
            trials+=[("broadopt",optimized,"examples/original/zram.ko"),
                     ("joint",optimized,"examples/edited/zram.ko")]
            modules=["--before","examples/original/zram.ko","--after","examples/edited/zram.ko"]
            node(*modules,"--extract",CFILE,"--output","zram-example")
            out=folder/"zram-example"
            evidence=read(out/"evidence.json")
            if ([row["path"] for row in evidence["report"]["changed"]]!=[CFILE]
                    or evidence["report"]["panels"]):
                raise ValueError("unexpected driver comparison or ambiguous measurement")
            for side,key in (("before","broadbase"),("after","joint")):
                h=journal[key]["source_sha256"]
                if digest(out/(side+".c"))!=h or evidence["file"][side]!=h:
                    raise ValueError("driver evidence mismatch for "+side)
            combined=json.loads(node("--before",image,"--after",optimized,*modules,"--json"))
            if (combined["before"]["candidates"]!=["broadbase"] or combined["after"]["candidates"]!=["joint"]
                    or {r["path"] for r in combined["changed"]}!={CFILE,"net/ipv4/proc.c","fs/proc/task_mmu.c","fs/seq_file.c"}):
                raise ValueError("incorrect kernel plus driver comparison")
            effects=[m for m in combined["panels"] if m["panel"]=="joint"]
            if len(effects)!=1 or effects[0]["contrast"]!="combined" or effects[0]["pairs"]!=7:
                raise ValueError("missing measured kernel plus driver result")
            print("Verified module-only and combined source comparison",flush=True)
    for key,boot,module in trials:
        ref=journal[key]
        if digest(folder/boot)!=ref["image"] or digest(folder/module)!=ref["binary"]:
            raise ValueError("wrong binary example")
        args=["--binary",boot,"--binary",module]
        doc=json.loads(node(*args,"--json","Where is start_kernel?"))
        if doc["build"]!=key or doc["identity"]["id"]!=key:
            raise ValueError("failed to identify "+key)
        node(*args,"--extract",ref["source"],"--output",key+".c")
        if digest(folder/(key+".c"))!=ref["source_sha256"]:
            raise ValueError("incorrect source for "+key)
        print("Verified",key,ref["source"],ref["source_sha256"],flush=True)


def pack(page,out,wide=True,root=ROOT):
    files,data=inventory(page,wide,root)
    keys=sorted(set(files)|set(data))
    index={k:digest(files[k]) if k in files else hashlib.sha256(data[k]).hexdigest() for k in keys}
    data["SHA256SUMS"]="".join(f"{value}  {k}\n" for k,value in index.items()).encode()
    if out.exists():
        raise FileExistsError(out)
    with tempfile.TemporaryDirectory(dir=out.parent) as scratch:
        tmp=Path(scratch)
        archive=tmp/"starter.zip"
        with zipfile.ZipFile(archive,"x") as z:
            for name in [*keys,"SHA256SUMS"]:
                record=zipfile.ZipInfo(BASE+name,STAMP)
                record.external_attr=0o100644<<16
                record.compress_type=zipfile.ZIP_STORED if name.endswith(".bzImage") else zipfile.ZIP_DEFLATED
                with z.open(record,"w") as f:
                    if name in data:
                        f.write(data[name])
                    else:
                        with files[name].open("rb") as source:
                            shutil.copyfileobj(source,f,1024**2)
        with zipfile.ZipFile(archive) as z:
            if z.namelist()!=[BASE+k for k in [*keys,"SHA256SUMS"]]:
                raise ValueError("unexpected starter files")
            z.extractall(tmp)
        folder=tmp/BASE
        if (folder/"SHA256SUMS").read_bytes()!=data["SHA256SUMS"] or any(
                digest(folder/name)!=value for name,value in index.items()):
            raise ValueError("starter readback mismatch")
        check(folder,wide)
        archive.rename(out)
    print(out.name,out.stat().st_size,digest(out),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("page",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--network-only",action="store_true")
    a=p.parse_args()
    pack(a.page,a.output,not a.network_only)
