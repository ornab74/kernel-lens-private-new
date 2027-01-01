"""Time a fixed collection of complete executables, before and after individual validation."""

from argparse import ArgumentParser
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
from statistics import median
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns

import numpy as np

import validate_batch as study
from validate_batch import HERE, WORDS, WRITER, MEMBER, lanes, compose, require, DOMAIN, review, digest
import bench


RAW, REPORT = HERE/"observations.json", HERE/"speed.json"
WIDTHS = {"one":1,"sixteen":16,"all":256}
METHODS = ("original",*WIDTHS,"resident")
N, ROUNDS = 32,5
TEST = DOMAIN+DOMAIN[:15]


def sources():
    files = ["TIMING.md","time_batch.py","evidence.json","../lab/bench.py"]
    evidence = json.loads(study.RESULT.read_bytes())
    require(study.sources() == evidence["sources"] and not evidence["errors"], "correctness changed")
    return {key:digest((HERE/key).read_bytes()) for key in files}


def schedule():
    for turn in range(ROUNDS):
        for i in bench.order("archive-groups", turn, -1, range(N)):
            for method in bench.order("archive-methods", turn, i, METHODS):
                yield turn,i,method


def expected(rows):
    prompts, files, curves = [], [], []
    for prompt,steps in rows:
        ops = tuple(("sub" if name == "subtract" else name,n) for name,n in steps)
        prompts.append(prompt)
        files.append(review.construct(ops,True))
        curves.append(study.words.control(steps))
    return prompts,files,curves


def tasks():
    cohort = [expected(rows) for rows in study.chunks(study.new())]
    require(len(cohort) == N and all(len(item[0]) == 256 for item in cohort)
            and len({y for _,_,ys in cohort for y in ys}) == N*256, "unexpected cohort")
    return cohort


def identifiers(cohort):
    def hash_list(items):
        return digest(b"".join(sha256(v).digest() for v in items))
    return [{"prompts":hash_list(p),"files":hash_list(f),"curves":hash_list(y),
             "program_bytes":sum(map(len,f))} for p,f,y in cohort]


def original(prompt):
    pipe = subprocess.PIPE
    with subprocess.Popen([WORDS/"proof-words"],stdin=pipe,stdout=pipe,stderr=pipe) as a:
        with subprocess.Popen([lanes.WRITER],stdin=a.stdout,stdout=pipe,stderr=pipe) as b:
            a.stdout.close()
            a.stdout = None
            try:
                _,err1 = a.communicate(prompt,timeout=30)
                blob,err2 = b.communicate(timeout=30)
            except BaseException:
                a.kill()
                b.kill()
                raise
            require(a.returncode == b.returncode == 0 and not err1 and not err2, "pipeline")
            return blob


def create(kind, prompts):
    if kind == "original":
        return [original(p) for p in prompts], []
    if kind == "resident":
        return [compose.image(p) for p in prompts], []
    archives, files = [], []
    for block in study.chunks(prompts, WIDTHS[kind]):
        message = b"\n".join(block)+b"\n"
        result = bench.step([WRITER],message,capture_output=True)
        require(not result.stderr, "writer diagnostics")
        data = result.stdout
        require(len(data) == len(block)*MEMBER+1024, "unexpected archive length")
        archives.append((data,len(block)))
        for j in range(len(block)):
            start = MEMBER*j+512
            size = int.from_bytes(data[start+96:start+104],"little")
            require(777 <= size <= 869, "incorrect program length")
            files.append(data[start:start+size])
    return files,archives


def verify_archives(archives,files):
    index = 0
    for raw,n in archives:
        # Full record checks without a second, redundant instruction decode.
        require(raw[-1024:] == compose.TRAILER, "bad end markers")
        for j in range(n):
            require(raw[j*MEMBER:(j+1)*MEMBER] == compose.member(j+1,files[index]), "bad USTAR")
            index += 1
    require(not archives or index == len(files), "missing program")


def run_one(kind, group, root):
    prompts, wanted, curves = group
    start = perf_counter_ns()
    programs, archives = create(kind,prompts)
    generated = perf_counter_ns()
    require(programs == wanted, "different files")
    verify_archives(archives,programs)
    for i,(elf,y) in enumerate(zip(programs,curves,strict=True)):
        steps, wide = review.decode(elf)
        require(wide and review.curve(steps) == y, "wrong function")
        target = root/f"filter-{i+1:03}"
        with target.open("xb") as out:
            out.write(elf)
            os.fchmod(out.fileno(),0o700)
        require(target.read_bytes() == elf, "bad file write")
        run = bench.step([target],TEST,capture_output=True)
        require(not run.stderr and run.stdout == TEST.translate(y), "wrong output")
    end = perf_counter_ns()
    return {"create_ns":generated-start, "through_ns":end-start,
            "archive_bytes":sum(len(raw) for raw,n in archives),
            "executions":len(programs),"checked_bytes":len(programs)*len(TEST),
            "files":digest(b"".join(sha256(app).digest() for app in programs))}


def idle():
    for path in Path("/proc").glob("[0-9]*/comm"):
        try:
            require(not path.read_text().startswith("qemu-system"), "active guest")
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            pass


def collect(smoke):
    require(smoke or not RAW.exists(), "use published timing data")
    cpu = min(os.sched_getaffinity(0))
    os.sched_setaffinity(0,{cpu})
    compose.model()
    warm = expected([(study.PROMPT,(("halve",None),("add",37),("invert",None)))]*(4 if smoke else 256))
    for name in METHODS:
        with TemporaryDirectory() as root:
            if not smoke:
                idle()
                require(subprocess.check_output(["stat","-f","-c","%T",root]).strip() == b"tmpfs",
                        "temporary files must be memory-backed")
            run_one(name,warm,Path(root))
    if smoke:
        print("Five creation paths validated on the familiar prompt.")
        return
    code,cohort = sources(),tasks()
    identities = identifiers(cohort)
    results = []
    for turn,i,name in schedule():
        if len(results) % (N*len(METHODS)) == 0:
            idle()
        with TemporaryDirectory() as root:
            row = run_one(name,cohort[i],Path(root))
        require(row["files"] == identities[i]["files"], "output hash differs")
        results.append({"turn":turn,"group":i,"method":name,**row})
        if len(results) % 40 == 0:
            print("Verified", len(results)*256, "creations",flush=True)
    idle()
    return {"cpu":cpu, "model":next(line.split(":",1)[1].strip() for line in
            Path("/proc/cpuinfo").read_text().splitlines() if line.startswith("model name")),
            "python":platform.python_version(),"numpy":np.__version__,"arch":platform.machine(),
            "sources":code,"groups":identities,"records":results}


def summarize(data):
    require(data["sources"] == sources() and data["groups"] == identifiers(tasks()), "cohort mismatch")
    records = data["records"]
    require([(r["turn"], r["group"], r["method"]) for r in records] == list(schedule()),
            "incomplete timing schedule")
    get = {}
    for r in records:
        i,name = r["group"],r["method"]
        get[r["turn"],i,name] = r
        require(0 < r["create_ns"] < r["through_ns"] and r["executions"] == 256 and
                r["files"] == data["groups"][i]["files"] and r["checked_bytes"] == 256*len(TEST)
                and r["archive_bytes"] == (256*MEMBER+1024*(256//WIDTHS[name]) if name in WIDTHS else 0),
                "incorrect record")
    report = {"functions":N*256,"groups":N,"group_size":256,"rounds":ROUNDS,
              "generated_and_verified":len(records)*256, "stream_bytes":len(records)*256*len(TEST),
              "methods":{},"primary":{}}
    draws = np.random.Generator(np.random.PCG64(19432)).integers(0,N,(40000,N))
    for name in METHODS:
        stats = {}
        for clock,limit in (("create_ns",10.0),("through_ns",1.10)):
            times = [r[clock] for r in records if r["method"] == name]
            ratio = np.array([median(get[t,i,name][clock]/get[t,i,"all"][clock] for t in range(ROUNDS))
                              for i in range(N)])
            stats[clock] = {"group_ms":bench.stats(n/1e6 for n in times),
                            "median_per_program_us":round(median(times)/256000,6),
                            "programs_per_second_at_median":round(256e9/median(times),6),
                            "paired_over_all":round(float(np.median(ratio)),6),
                            "groups_all_faster":int(sum(ratio>1))}
            if name == "one":
                boot = np.median(ratio[draws], axis=1)
                limits = np.quantile(boot,[.0125,.9875])
                report["primary"][clock] = {"ratio":stats[clock]["paired_over_all"],
                    "interval":limits.round(6).tolist(),"required":limit,"pass":bool(limits[0]>limit)}
        report["methods"][name] = stats
    return report


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("action",choices=("smoke","record","verify"))
    action = cli.parse_args().action
    if action == "smoke":
        collect(True)
        raise SystemExit
    if action == "record":
        data = collect(False)
        with RAW.open("x") as f:
            json.dump(data,f,separators=(",",":"))
            f.write("\n")
    output = summarize(json.loads(RAW.read_bytes()))
    content = (json.dumps(output,indent=2)+"\n").encode()
    if action == "record":
        with REPORT.open("xb") as f:
            f.write(content)
    require(REPORT.read_bytes() == content, "timing replay differs")
    print(output["primary"])
