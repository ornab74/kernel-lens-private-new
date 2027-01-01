"""Functional tests for the generated program and its closed widget vocabulary."""

from itertools import product
from pathlib import Path
import json
import os
from tempfile import TemporaryDirectory
import subprocess
import sys
import unittest

from engine import interpret, describe
from native import PAGE, PREFIX, PALETTES, WIDGETS, Window, decode, elf, save
from proof_runtime import recover, report


APP = Path(__file__).resolve().with_name("hello-proof")


class ProofTests(unittest.TestCase):
    def test_generation_and_decoding(self):
        for kind, color, text, minor in product(WIDGETS, PALETTES, (
                "hello proof", "message", "composer", "s", "purple clock",
                "héllo ∑ ᛞ", "界"*64, '"one" and two'), range(10, 14)):
            spec = Window(kind, text, color)
            raw = elf(spec, minor)
            self.assertEqual(len(raw), PREFIX)
            self.assertEqual(decode(raw), (spec, minor))
            self.assertEqual(interpret(describe(spec)), spec)

    def test_malformed_prompt(self):
        for bad in ("", " ", '"unfinished', '"a" "b"', "a"*65, "a\nb", "a\0b"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                interpret(bad)

    def test_prompts(self):
        for prompt, expected in [
            ('Make a simple Linux CustomTkinter window that says "hello proof"', Window()),
            ("hello proof", Window()), ("Say hello proof in green", Window()),
            ('Show "red clock" in blue', Window("message", "red clock", "blue")),
            ('Keep score in purple', Window("counter", "Clicks", "violet")),
            ('A gold clock called "Home"', Window("clock", "Home", "gold")),
            ('An orange tally titled "Small wins"', Window("counter", "Small wins", "coral"))]:
            self.assertEqual(interpret(prompt), expected)

    def test_roundtrip_and_fail_closed(self):
        raw = elf(Window())
        for offset in (0, 64, 717, PAGE-4, PAGE+137, PAGE*2, PAGE*3, PREFIX-1):
            wrong = bytearray(raw)
            wrong[offset] ^= 1
            with self.assertRaises(ValueError):
                decode(wrong)
        with self.assertRaises(ValueError):
            decode(raw[:-1])

    def test_different_text_changes_no_symbols_or_executable_permissions(self):
        original = elf(Window())
        for change in ("Ω"*32, "test", "blue", "x'y", "🍋"):
            updated = elf(Window(text=change))
            self.assertEqual(original[PAGE*2:PAGE*3], updated[PAGE*2:PAGE*3])
            self.assertEqual(original[:0x2b0], updated[:0x2b0])

    def test_reject_overwrite(self):
        with TemporaryDirectory() as home:
            p = Path(home)/"one"
            save(p, elf(Window()))
            with self.assertRaises(FileExistsError):
                save(p, b"")
            self.assertEqual(p.read_bytes(), elf(Window()))

    def test_roundtrip_project(self):
        raw = APP.read_bytes()
        with TemporaryDirectory() as home:
            folder = Path(home)/"example"
            copy = Path(home)/"another"
            recover(folder, raw)
            subprocess.run([sys.executable, "-B", folder/"window.py", "--output", copy],
                           capture_output=True, check=True, timeout=15)
            self.assertEqual(raw, copy.read_bytes())
            with self.assertRaises(FileExistsError):
                recover(folder, raw)

    def test_actual_native_and_portable_invocation(self):
        expected = json.loads(json.dumps(report(APP.read_bytes())))
        for command in ([APP], [sys.executable, "-I", "-B", APP]):
            out = subprocess.check_output([*command, "--inspect"], timeout=15)
            self.assertEqual(json.loads(out), expected)
            with TemporaryDirectory() as here:
                child = Path(here)/"child"
                label = """x'); print(123); #"""
                subprocess.run([*command, "--output", child, "--prompt", f'A blue clock called "{label}"'],
                               check=True, capture_output=True, timeout=15)
                self.assertEqual(decode(child.read_bytes())[0], Window("clock", label, "blue"))
                self.assertEqual(json.loads(subprocess.check_output([child, "--inspect"], timeout=15))
                                 ["calls"][1], ["clock", label])

    @unittest.skipUnless(os.environ.get("DISPLAY"), "needs a graphical display")
    def test_desktop(self):
        data = json.loads(subprocess.check_output([APP, "--smoke-test"], timeout=30))
        self.assertTrue(data["visible"] and data["clock"] and data["counter"] and
                        data["build"] and data["recovered_source"])
        self.assertEqual(data["initial_text"], "hello proof")
