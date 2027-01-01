"""All numeric arguments, new compositions, negative controls and recovered C."""

from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import fit
from fit import HERE, PROBES, WRITER, require
from pixels import DOMAIN, catalog
import readback


ROOT = HERE.parent/"lab"
RESULT = HERE/"evidence.json"
VERBS = {
    "add": ("add", "brighten", "raise", "increase"),
    "subtract": ("subtract", "darken", "lower", "decrease"),
    "invert": ("invert", "complement", "negative"),
    "double": ("double", "twice"),
    "halve": ("halve", "half"),
}
UNSEEN = tuple(k for k in range(1, 256) if k not in PROBES)
SAMPLE = DOMAIN*32+DOMAIN[:251][::-1]


def control(steps):
    """A specification written without machine encodings or learned selectors."""
    y = DOMAIN
    for name, number in steps:
        if name == "add":
            y = bytes(min(255, x+number) for x in y)
        elif name == "subtract":
            y = bytes(max(0, x-number) for x in y)
        elif name == "double":
            y = bytes(min(255, x+x) for x in y)
        elif name == "halve":
            y = bytes(x//2 for x in y)
        elif name == "invert":
            y = bytes(255-x for x in y)
        else:
            raise ValueError("unknown operation")
    return y


def single():
    for op, verbs in VERBS.items():
        for n in (range(1, 256) if op in ("add", "subtract") else [None]):
            for verb in verbs:
                text = verb if n is None else f"{verb} {n}"
                yield text.encode(), ((op, n),)


def compositions(count=4096):
    previous = set(catalog(4))
    require(len(previous) == 85258, "unexpected earlier cohort")
    previous.update(control(steps) for _, steps in single())
    chosen = 0
    for counter in range(100000):
        h = sha256(b"proof-words-compositions-v1/"+str(counter).encode()).digest()
        steps, phrases = [], []
        for i in range(2+h[0] % 3):
            j = 1+i*4
            op = tuple(VERBS)[h[j] % len(VERBS)]
            synonyms = VERBS[op]
            token = synonyms[h[j+1] % len(synonyms)]
            if op in ("add", "subtract"):
                number = UNSEEN[h[j+2] % len(UNSEEN)]
                clause = token+(f" {number}" if token in ("add", "subtract") else
                                f" the brightness by {number}")
            else:
                number = None
                clause = token
            phrases.append(clause.upper() if h[j+3] < 32 else clause)
            steps.append((op, number))
        y = control(steps)
        if all(n is None for _, n in steps) or y in previous or min(y) == max(y):
            continue
        previous.add(y)
        chosen += 1
        yield " then ".join(phrases).encode(), tuple(steps)
        if chosen == count:
            return
    raise ValueError("undersized cohort")


def rejected():
    yield from [b"", b"  ", b" THEN ", b"then add 85", b"HALF then", b"the image",
                b"add", b"add 0", b"add 01", b"add 256", b"add -2", b"add 999999999",
                b"add 85 85", b"subtract 102k", b"12k subtract", b"twice 1",
                b"invert 85", b"HALF halve", b"add 85 subtract 85", b"invert then then double",
                b"invert then half then twice then invert then half", b"invert a23456789abcdef",
                b"a"*16, b"halve"+b" "*(512-5), b"a"*2048, b"please do not invert",
                b"invert just the left side", b"resize the image", b"invert if dark",
                "inve\u0301rt".encode(), b"double\0", b"invert?", b"add 85.5",
                b"add85", b"add 85x", b"brighten by 1e2", b"brighten by 001"]
    for i in range(256):
        if i not in b" \t\n\r":
            yield b"invert"+bytes([i])


def write_prompt(text):
    proc = subprocess.run([WRITER], input=text, capture_output=True, timeout=10)
    require(not proc.stderr, "writer diagnostics")
    return proc.returncode, proc.stdout


def boundaries(model):
    for prompt in rejected():
        try:
            fit.predict(model, prompt)
        except ValueError:
            pass
        else:
            raise ValueError(f"expected reference refusal on {prompt!r}")
        require(write_prompt(prompt) == (2, b""), f"unsafe acceptance on {prompt!r}")
    for prompt in (b"\r\tHaLf  \n", b"halve"+b" "*(511-5)):
        require(write_prompt(prompt) == (0, fit.image(readback.body("halve"))), "spacing or length")
    with open("/dev/full", "wb") as sink:
        p = subprocess.run([WRITER], input=b"invert", stdout=sink, stderr=subprocess.PIPE, timeout=10)
        require(p.returncode == 1 and not p.stderr, "missing I/O failure")
    return {"refused_with_empty_output": len(list(rejected())), "accepted_boundaries": 2,
            "full_output_device_error": 1}


def process(elf, response, sample, root):
    # Execute only the new, canonical file which has already passed the operand checks.
    path = root/"filter"
    path.write_bytes(elf)
    path.chmod(0o700)
    run = subprocess.run([path], input=sample, capture_output=True, timeout=10)
    return run.returncode == 0 and not run.stderr and run.stdout == sample.translate(response)


def compiled(images, root):
    subprocess.run(["gcc", "-c", ROOT/"baseline/entry.S", "-o", root/"entry.o"], check=True)
    for elf, y in images:
        app = root/"control"
        subprocess.run(["gcc", "-O2", "-ffreestanding", "-static", "-nostdlib", root/"entry.o",
                        "-x", "c", "-", "-o", app], input=readback.source(elf).encode(), check=True)
        run = subprocess.run([app], input=SAMPLE, capture_output=True, check=True, timeout=10)
        require(not run.stderr and run.stdout == SAMPLE.translate(y), "recovered source mismatch")
    return len(images)


def nearest():
    same = rule = total = 0
    for op in ("add", "subtract"):
        for value in UNSEEN:
            k = min(PROBES, key=lambda x: abs(x-value))
            desired = control([(op, value)])
            same += int(control([(op, k)]) == desired)
            known = fit.image(readback.body(op, value))
            rule += int(control(readback.decode(known)) == desired)
            total += 1
    return {"held_words": total, "nearest_training_word": same, "manual_rule": rule}


def check_groups():
    model = fit.train()
    require(set(w for w, row in model.items() if row) ==
            set(w for words in VERBS.values() for w in words), "missing command")
    record = {"sources": {k: sha256((HERE/k).read_bytes()).hexdigest() for k in (
        "PLAN.md", "examples.txt", "model.json", "proof-words", "fit.py", "emit.py",
        "validate_words.py", "readback.py", "../lab/brain.py", "../lab/raster.py",
        "../lab/pixels.py", "../lab/baseline/entry.S")},
        "negative_controls": boundaries(model), "comparators": nearest(), "groups": {}}
    mismatches, images, single_words, single_y = [], [], set(), set()
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        for group, cases in (("single", single()), ("compositions", compositions())):
            digest = sha256()
            counts, accepted = Counter(), Counter()
            seen = set()
            for i, (text, expected) in enumerate(cases):
                if group == "single":
                    op, n = expected[0]
                    label = "fixed" if n is None else op+("_training" if n in PROBES else
                                                         "_exploratory" if n == 37 else "_fresh")
                else:
                    label = str(len(expected))+"_clauses"
                counts[label] += 1
                y = control(expected)
                seen.add(y)
                status, data = write_prompt(text)
                digest.update(sha256(text).digest()+sha256(data).digest()+y)
                try:
                    require(status == 0 and data == fit.image(fit.predict(model, text)), "writer disagreement")
                    require(readback.decode(data) == expected, "readback disagreement")
                    require(process(data, y, SAMPLE, root), "execution disagreement")
                except (ValueError, subprocess.TimeoutExpired) as exc:
                    mismatches.append({"text": text.decode(), "reason": str(exc)})
                    continue
                accepted[label] += 1
                if group == "single" and n in UNSEEN:
                    single_words.add(data[514:-1])
                    single_y.add(y)
                if i % 128 == 0:
                    images.append((data, y))
            record["groups"][group] = {"prompts": sum(counts.values()), "distinct_functions": len(seen),
                                       "attempted": dict(counts), "passed": dict(accepted),
                                       "verified_bytes": sum(accepted.values())*len(SAMPLE),
                                       "ordered_digest": digest.hexdigest()}
            print(group, dict(accepted), len(mismatches), "mismatches", flush=True)
        record["held_out"] = {"distinct_words": len(single_words), "distinct_functions": len(single_y)}
        record["recovered_c_checks"] = compiled(images, root)
    record["mismatches"] = mismatches
    return record


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true", help="record once in a new evidence file")
    args = cli.parse_args()
    if args.record:
        require(not RESULT.exists(), "already recorded")
    report = check_groups()
    raw = (json.dumps(report, indent=2)+"\n").encode()
    if args.record:
        with RESULT.open("xb") as out:
            out.write(raw)
    else:
        require(RESULT.read_bytes() == raw, "replay discrepancy")
    require(not report["mismatches"], "see mismatches")
