"""Verify both revisions through the user-facing CLI and frozen examples."""
import json
import unittest

from app import describe, write
from language import DEFAULTS, ROOT, choices, command


class Revised(unittest.TestCase):
    def test_all_160_fixed_forms(self):
        old = json.loads((ROOT/"validation.json").read_bytes())["records"]
        new = json.loads((ROOT/"wide/validation.json").read_bytes())["fixed"]
        gates = json.loads((ROOT/"compact/validation.json").read_bytes())["results"]
        for k in DEFAULTS:
            for bits in choices():
                name = k+"-"+"".join(map(str, bits))
                text = command(k, bits, DEFAULTS[k][1]).decode()
                a, first = write(text, True)
                b, second = write(text)
                self.assertEqual(a["sha256"], old[name]["image"])
                self.assertEqual(b["sha256"], gates[name]["policy"] if k == "gate" else new[name]["elf"])
                for data in [first, second]:
                    self.assertEqual(describe(data)[0]["prompt"], text)

    def test_known_sources(self):
        for folder in sorted((ROOT/"wide/examples").iterdir()):
            text = (ROOT/"examples"/folder.name/"prompt.txt").read_text().strip()
            _, program = write(text, second=True)
            self.assertEqual(program, (folder/"app").read_bytes())
            self.assertEqual(describe(program)[1].source(program), (folder/"recovered.c").read_bytes())
            for i in (0, 330, 4095, 4160, 4607):
                broken = bytearray(program)
                broken[i] ^= 1
                with self.assertRaises(ValueError):
                    describe(broken)

    def test_longest_pipeline(self):
        text = "column 65535 | "+"at least 4294967295 | "*128+"sum"
        for original in (True, False):
            _, program = write(text, original)
            self.assertEqual(describe(program)[0]["prompt"], text)
            for bad in (text.replace("65535", "65536"), text.replace("sum", "plus 0 | sum")):
                with self.assertRaises(ValueError):
                    write(bad, original)


if __name__ == "__main__":
    unittest.main()
