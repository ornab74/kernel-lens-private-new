"""Replay evidence from a trusted release. Never refit a model or overwrite a result."""

from argparse import ArgumentParser
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import zlib


os.environ["OPENBLAS_NUM_THREADS"] = os.environ["OMP_NUM_THREADS"] = "1"
import bits  # noqa: E402
import brain  # noqa: E402
import causal  # noqa: E402
import factory  # noqa: E402
import join  # noqa: E402
import learn  # noqa: E402
from pixels import population, require, split  # noqa: E402


HERE = Path(__file__).resolve().parent


def file_digest(path):
    return sha256(path.read_bytes()).hexdigest()


def records():
    receipts = {p.stem: json.loads(p.read_bytes()) for p in learn.DATA.glob("*.json")}
    hashes = 0
    for name, doc in receipts.items():
        for key in ("code", "sources", "source"):
            for relative, expected in doc.get(key, {}).items():
                path = HERE/relative
                require(path.resolve().is_relative_to(HERE) and file_digest(path) == expected,
                        f"different {relative} in {name}")
                hashes += 1
    train, test = split()
    _, one = learn.load()
    _, two = bits.load()
    _, three = causal.load()
    require(all(one[k] == v for k, v in learn.registration(train).items()), "first registration")
    require(all(two[k] == v for k, v in bits.protocol(train).items()), "bit registration")
    require(three["code"] == causal.provenance(), "conditional registration")
    require(receipts["accuracy"]["population"] == population() and
            receipts["accuracy"]["training_sha256"] == file_digest(learn.DATA/"training.json") and
            receipts["accuracy"]["held_out_digest"] == learn.signature(test), "changed population")
    require(two["training_sha256"] == three["training_sha256"] == one["training_digest"],
            "changed partition")
    require(receipts["depth"]["model_sha256"] == receipts["bit-score"]["original_weights"] ==
            receipts["native"]["weights_sha256"] == receipts["backward"]["weights_sha256"] ==
            receipts["portability"]["weights_sha256"] == one["weights_sha256"], "original model")
    require(three["encoder_sha256"] == receipts["bit-score"]["bit_weights"] == two["weights_sha256"],
            "independent bits")
    require(three["weights_sha256"] == receipts["causal-score"]["weights_sha256"] ==
            receipts["brain"]["weights_sha256"], "causal model")
    require((HERE/"proof-factory").read_bytes() == factory.IMAGE, "factory mismatch")
    for program, data, receipt in ((brain.PROGRAM, brain.build(), receipts["brain"]),
                                   (join.PROGRAM, join.build(), receipts["join"])):
        require(program.read_bytes() == data and file_digest(program) == receipt["program_sha256"],
                "different native generator")
    require(receipts["native"]["screenshot_sha256"] == file_digest(HERE.parent/"hello-proof.png") and
            receipts["native"]["green_channel_sha256"] ==
            learn.digest(zlib.decompress((learn.DATA/"channel.zlib").read_bytes())), "changed raster")
    require(receipts["brain"]["different"] == [] and
            receipts["brain"]["native"]["executed"] ==
            receipts["causal-score"]["diagnostics"]["four"]["native_runs"], "native disagreement")
    n = len(test)
    require(sum(receipts["brain"]["native"].values()) == n == receipts["join"]["groups"]["held"]["programs"]
            == receipts["native"]["counts"]["task_count"] == receipts["portability"]["summary"]["functions"],
            "incomplete population")
    require(receipts["join"]["groups"]["training"]["programs"] == len(train), "short training replay")
    print("Checked", len(receipts), "records,", hashes, "source references and three frozen networks.",
          flush=True)


def chronology():
    # Check each frozen protocol and each first published result against the working copy.
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=HERE, text=True).strip()
    def start(name):
        path = "binary-first/lab/"+name
        ids = git("log", "--reverse", "--format=%H", "--diff-filter=A", "--", ":(top)"+path).splitlines()
        require(len(ids) == 1, "missing or repeated first publication "+name)
        first, = ids
        if name == "JOIN.md":
            # One append-only extension expanded the population before measurement.
            final = "55e8f26900bf9db5dd87d8310e51305fdd571ccc"
            require(first == "ea0ec77ab4f16e815f3e0c19a0112c9e471fd73e" and
                    git("merge-base", first, final) == first and
                    git("show", final+":"+path).startswith(git("show", first+":"+path)+"\n"),
                    "unexpected join protocol history")
            first = final
        require(git("rev-parse", first+":"+path) == git("rev-parse", "HEAD:"+path) ==
                git("hash-object", "--", name), "changed published file "+name)
        return first
    chains = [
        ["PLAN.md", "results/model.f32", "results/accuracy.json", "BACKWARD.md", "results/backward.json"],
        ["BACKWARD.md", "results/backward.json", "DEPTH.md", "results/depth.json"],
        ["PLAN.md", "results/native.json", "results/portability.json"],
        ["BITS.md", "results/bits.f32", "results/bit-score.json", "CAUSAL.md",
         "results/causal.f32", "results/causal-score.json", "BRAIN.md", "results/brain.json"],
        ["bitstudy.py", "results/bits.f32"], ["causal_study.py", "results/causal.f32"],
        ["JOIN.md", "results/join.json"],
    ]
    for plan, data in [("TIMING.md", "timings.json"), ("WRITERS.md", "writer-times.json"),
                       ("TINY.md", "tiny-times.json")]:
        if (learn.DATA/data).is_file():
            chains.append([plan, "results/"+data])
    commits = {s: start(s) for s in sorted({s for chain in chains for s in chain})}
    for chain in chains:
        for early, late in zip(chain, chain[1:]):
            a, b = commits[early], commits[late]
            require(a != b and git("merge-base", a, b) == a, f"publication order {early}, {late}")
    print("Checked publication order and frozen contents for", len(commits), "files.", flush=True)


def command(*args, cwd=HERE):
    print("Checking", " ".join(args), flush=True)
    subprocess.run([sys.executable, "-B", *args], check=True, cwd=cwd)


def run(args):
    records()
    if args.history:
        chronology()
    for data, report, script in (("timings.json", "speed.json", "bench.py"),
                                 ("writer-times.json", "writers.json", "writers.py"),
                                 ("tiny-times.json", "tiny.json", "tiny.py")):
        paths = [learn.DATA/data, learn.DATA/report]
        if any(p.exists() for p in paths):
            require(all(p.exists() for p in paths), "incomplete timing record")
            command(script, "verify")
    command("-m", "unittest", "test_lab", "test_writers")
    command("direct.py", "check")
    studio = HERE.parent/"studio"
    command("build.py", "--verify", cwd=studio)
    command("bitpage.py", "--verify", cwd=studio)
    if args.full:
        command("learn.py", "verify")
        for script in ("reason", "validate", "depth", "bitstudy", "causal_study",
                       "validate_brain", "validate_join"):
            command(script+".py", "--verify")
    if args.ports:
        command("validate_ports.py", "--verify")
    if args.browser:
        flags = ["--full"] if args.full else []
        command("check.py", *flags, *(["--ports"] if args.ports else []), cwd=studio)
        command("check_bits.py", *flags, cwd=studio)
    print("All requested checks passed.", flush=True)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--history", action="store_true", help="requires complete Git history")
    cli.add_argument("--full", action="store_true", help="repeat the full Linux x86-64 experiments")
    cli.add_argument("--ports", action="store_true", help="also replay the emulator records")
    cli.add_argument("--browser", action="store_true", help="exercise both pages with Playwright")
    run(cli.parse_args())
