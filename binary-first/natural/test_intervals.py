"""Composition, arithmetic and isolation tests for the learned action writer."""
import json
from pathlib import Path
from random import Random
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from certify import compare
from direct import image
from program import Action, Plan, SIG, parse
from reader import decode
from recover import recover
from shared import ROOT, encode
import writer


def synthesized(seed, size=700):
    """Non-executed, diverse compositions. Test destinations, register reuse and literal pools."""
    rng = Random(seed)
    strings = [b""]+[f"item {i}".encode() for i in range(400)]
    steps = [Action("set", (("d",i), ("n",i))) for i in range(256)]
    steps.extend(Action("store", (("a",i%16), ("n",i), ("s",i+1))) for i in range(400))
    last = len(steps)+size
    kinds = sorted(SIG)
    for _ in range(size):
        op = rng.choice(kinds)
        fields = []
        for tag in SIG[op]:
            t = rng.choice(("v","s","n")) if tag == "v" else tag
            x = {"v":rng.randrange(256), "d":rng.randrange(256), "s":rng.randrange(len(strings)),
                 "n":rng.getrandbits(64)-(1<<63), "a":rng.randrange(16), "l":rng.randint(0,last)}[t]
            fields.append((t,x))
        steps.append(Action(op,tuple(fields)))
    steps.append(Action("stop",()))
    return Plan(tuple(steps), tuple(strings))


def stage(folder, names):
    for name in names.split():
        file = folder/name
        file.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT/name, file)


def isolated(directory, *cmd):
    return subprocess.run([sys.executable, "-B", "-S", "proof.py", *cmd],
                          cwd=directory, env={"PATH":"", "LC_ALL":"C.UTF-8", "TMPDIR":str(directory)},
                          timeout=15, capture_output=True, check=True)


class IntervalTest(unittest.TestCase):
    def test_signatures(self):
        teacher = json.loads((ROOT/"weights.json").read_bytes())
        fitted = json.loads((ROOT/"intervals.json").read_bytes())
        rows = compare(teacher, fitted)
        self.assertEqual(rows["signatures"], sum(3**s.count("v") for s in SIG.values()))
        self.assertEqual(len(rows["coverage"]), len(SIG))
        fitted["arguments"][2]["n"][64][-1] ^= 1
        self.assertRaises(ValueError, compare, teacher, fitted)

    def test_files(self):
        for path in sorted((ROOT/"examples").glob("*/app")):
            with self.subTest(path.parent.name):
                data = path.read_bytes()
                original = decode(data)
                self.assertEqual(image(original), writer.image(original))
                self.assertEqual(image(original), data)
                self.assertEqual(recover(data), (path.parent/"recovered.c").read_bytes())

    def test_long_compositions(self):
        for j in range(8):
            plan = synthesized(16531+j, 1391 if not j else 700)
            data = image(plan)
            self.assertEqual(decode(data), plan)
            self.assertEqual(data, writer.image(plan))

    def test_clean_program_and_lift(self):
        # The replay path gets no compiler on PATH, prebuilt application, offline
        # teacher, word model, problem collection or model server.
        with TemporaryDirectory() as tmp:
            build = Path(tmp)/"build"
            lift = Path(tmp)/"lift"
            minimal = "proof.py shared.py reader.py recover.py program.py lib/service.bin lib/abi.json lib/runtime.c"
            stage(build, minimal+" check.py elf.py blocks.py direct.py session.py local.py machine.py intervals.json")
            stage(lift, minimal)
            response = {"text":'PROGRAM\nx = token()\nprint(int(x)*(-3)+10)\nnl()\nEND'}
            (build/"reply").write_bytes(encode(response))
            (build/"in").write_bytes(b"-7")
            (build/"out").write_bytes(b"31\n")
            isolated(build, "replay", "reply", "result", "--case", "in", "out")
            shutil.copyfile(build/"result"/"app", lift/"program")
            isolated(lift, "recover", "program", "standalone.c")
            actual = (lift/"standalone.c").read_bytes()
            self.assertEqual(actual, (build/"result"/"recovered.c").read_bytes())
            self.assertNotIn(b"PROGRAM", actual)
            lines = isolated(lift, "read", "program").stdout
            decoded = parse(lines[lines.index(b"PROGRAM\n"):].decode())
            self.assertEqual(image(decoded), (lift/"program").read_bytes())


if __name__ == "__main__":
    unittest.main()
