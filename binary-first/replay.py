"""Replay Proof from a trusted checkout or ZIP without replacing any measurements."""

from argparse import ArgumentParser
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from proof_runtime import WHEELS, checked_wheel


HERE = Path(__file__).resolve().parent
os.environ.update(OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", PYTHONDONTWRITEBYTECODE="1")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def check(folder, *args):
    print(folder, *args, flush=True)
    subprocess.run([sys.executable, "-B", *args], check=True, cwd=HERE/folder)


def validate_files():
    for path in ("SHA256SUMS", "lab/PROGRAMS.sha256", "words/SHA256SUMS",
                 "lanes/SHA256SUMS", "batch/SHA256SUMS", "check/SHA256SUMS"):
        manifest = HERE/path
        for line in manifest.read_text().splitlines():
            expected, name = line.split()
            target = manifest.parent/name
            require(sha256(target.read_bytes()).hexdigest() == expected, f"changed {target}")
    for path, key in (("words/evidence.json", "sources"), ("lanes/evidence.json", "sources"),
                      ("batch/evidence.json", "sources"), ("check/evidence.json","sources"),
                      ("streams/certificate.json", "code")):
        record = HERE/path
        doc = json.loads(record.read_bytes())
        for filename, expected in doc[key].items():
            f = record.parent/filename
            require(sha256(f.read_bytes()).hexdigest() == expected, f"changed {f}")
    streams = json.loads((HERE/"streams/certificate.json").read_bytes())
    for name, item in streams["programs"].items():
        prefix = HERE/"streams/examples"
        for target, key in ((prefix/name, "image_sha256"), (prefix/(name+".c"), "source_sha256")):
            require(sha256(target.read_bytes()).hexdigest() == item[key], f"changed {target}")
    with TemporaryDirectory() as tmp, ZipFile(HERE/"hello-proof") as app:
        for name in WHEELS:
            (Path(tmp)/name).write_bytes(checked_wheel(name, app.read("wheel/"+name)))
        check(".", "build.py", "hello-proof", "--verify", "--wheels", tmp)


def chronology():
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=HERE, text=True).strip()
    require(git("rev-parse", "--is-shallow-repository") == "false", "complete checkout required")
    paths = [["streams/PLAN.md", "streams/writer.py", "streams/certificate.json"],
             ["streams/PLAN.md", "streams/writer.py", "streams/replay.py"],
             ["streams/PLAN.md", "streams/writer.py", "streams/results/markers.json"],
             ["words/PLAN.md", "words/model.json", "words/evidence.json", "words/TIMING.md"],
             ["words/PLAN.md", "words/proof-words", "words/evidence.json"],
             ["words/PLAN.md", "words/validate_words.py", "words/evidence.json"]]
    for f in ("pairs.txt", "lanes.py", "model.json", "machine.py", "proof-lanes",
              "validate_lanes.py", "review.py"):
        paths.append(["lanes/PLAN.md", "lanes/"+f, "lanes/evidence.json", "lanes/TIMING.md"])
    for f in ("TIMING.md", "measure.py"):
        paths.append(["lanes/"+f, "lanes/observations.json.gz"])
    for f in ("compose.py", "packager.py", "model.json", "proof-batch", "validate_batch.py"):
        paths.append(["lanes/observations.json.gz", "batch/PLAN.md", "batch/"+f,
                      "batch/evidence.json", "batch/TIMING.md"])
    if (HERE/"batch/observations.json").exists():
        for f in ("TIMING.md", "time_batch.py"):
            paths.append(["batch/"+f, "batch/observations.json"])
    for name in ("checker.py","proof-check","reference.py","validate_check.py"):
        paths.append(["batch/observations.json","check/PLAN.md","check/"+name,"check/evidence.json"])
    if (HERE/"check/observations.json").exists():
        for name in ("evidence.json","time_check.py"):
            paths.append(["check/"+name,"check/observations.json"])
    if (HERE/"words/observations.json").exists():
        paths.append(["words/TIMING.md", "words/observations.json"])
    if (HERE/"streams/results/transport.json").exists():
        paths.append(["streams/replay.py", "../hyperscale/transport/evidence/results.json",
                      "streams/results/transport.json"])
    order = git("rev-list", "--first-parent", "--reverse", "HEAD").splitlines()
    commit = {}
    for f in sorted({p for row in paths for p in row}):
        path = (HERE/f).resolve().relative_to(HERE.parent).as_posix()
        history = git("log", "--first-parent", "--format=%H", "--", ":(top)"+path).splitlines()
        require(len(history) == 1, "missing or revised "+f)
        revision, = history
        require(git("rev-parse", revision+":"+path) == git("hash-object", "--", f), "changed "+f)
        commit[f] = order.index(revision)
    # The diagnostic logs were known. Their reader and replay were published together.
    require(commit["streams/replay.py"] == commit["streams/results/markers.json"],
            "different marker replay history")
    for sequence in paths:
        require(all(commit[a] < commit[b] for a, b in zip(sequence, sequence[1:])),
                "wrong publication order "+str(sequence))
    print("Confirmed publication order for the stream, prompt, vector, batch and checker studies.", flush=True)


def run(args):
    validate_files()
    if args.history:
        chronology()
    if args.gui:
        require(os.environ.get("DISPLAY"), "the native GUI test needs an X display")
        check(".", "-m", "unittest", "test_proof")
    else:
        from test_proof import ProofTests
        selected = ["test_proof.ProofTests."+k for k in dir(ProofTests)
                    if k.startswith("test_") and k not in ("test_actual_native_and_portable_invocation",
                                                           "test_desktop")]
        check(".", "-m", "unittest", *selected)
    check("streams", "-m", "unittest", "test_streams")
    check("words", "emit.py")
    check("words", "-m", "unittest", "test_words")
    check("lanes", "machine.py")
    check("lanes", "-m", "unittest", "test_lanes")
    check("lanes", "measure.py", "verify")
    check("batch", "packager.py")
    check("batch", "-m", "unittest", "test_batch")
    if (HERE/"batch/observations.json").exists() or (HERE/"batch/speed.json").exists():
        check("batch", "time_batch.py", "verify")
    check("check", "checker.py")
    check("check", "-m", "unittest", "test_check")
    if (HERE/"check/observations.json").exists() or (HERE/"check/speed.json").exists():
        check("check", "time_check.py", "verify")
    check("studio", "wordpage.py", "--verify")
    if (HERE/"words/observations.json").exists() or (HERE/"words/speed.json").exists():
        check("words", "timing.py", "verify")
    if args.logs:
        for study in ("markers", "transport"):
            check("streams", "replay.py", study, "--verify")
    flags = ["--"+k for k in ("history", "full", "ports", "browser") if getattr(args, k)]
    check("lab", "verify.py", *flags)
    if args.full:
        check("streams", "verify.py", "--verify")
        check("words", "validate_words.py")
        check("lanes", "validate_lanes.py")
        check("batch", "validate_batch.py")
        check("check", "validate_check.py")
    if args.browser:
        check("studio", "check_words.py", *(["--full"] if args.full else []))
        check("studio", "check_batch.py", *(["--full"] if args.full else []))
    print("All selected Proof replays passed.", flush=True)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--gui", action="store_true", help="exercise the native app with Tk and an X display")
    cli.add_argument("--history", action="store_true", help="check publication order in a full Git clone")
    cli.add_argument("--browser", action="store_true", help="exercise three offline pages with Playwright")
    cli.add_argument("--full", action="store_true", help="rerun the complete x86-64 process experiments")
    cli.add_argument("--ports", action="store_true", help="also run ARM64 and RISC-V via QEMU user mode")
    cli.add_argument("--logs", action="store_true", help="recheck archived logs in the full repository")
    run(cli.parse_args())
