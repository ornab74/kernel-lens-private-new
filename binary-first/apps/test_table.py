"""Fast integration checks for the three released table writers. Standard library only."""
import gzip
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from app import describe, write
from language import ROOT
from proof import save
from table import reader


class TableTests(unittest.TestCase):
    def test_three_versions_same_contract(self):
        p = ROOT/"examples/pipe"
        text = (p/"prompt.txt").read_text().strip()
        versions = (("first", p), ("revised", ROOT/"wide/examples/pipe"), ("table", ROOT/"table/annotate"))
        codes, images = set(), set()
        for tag, folder in versions:
            info, raw = write(text, original=tag == "first", second=tag == "revised")
            self.assertEqual(info["revision"], tag)
            self.assertEqual(raw, (folder/"app").read_bytes())
            meta, decoder = describe(raw)
            self.assertEqual(meta["prompt"], text)
            c = decoder.source(raw)
            self.assertEqual(c, (folder/"recovered.c").read_bytes())
            codes.add(c.split(b"\n", 1)[1])
            images.add(raw)
        self.assertEqual((len(images), len(codes)), (3, 1))

    def test_aggregate_examples(self):
        with TemporaryDirectory() as d:
            for mode in ("stats", "histogram"):
                folder = ROOT/"table"/mode
                text = (folder/"prompt.txt").read_text().strip()
                meta, raw = write(text)
                self.assertEqual(meta["revision"], "table")
                self.assertEqual(raw, (folder/"app").read_bytes())
                self.assertEqual(reader.source(raw), (folder/"recovered.c").read_bytes())
                for settings in ({"original": True}, {"second": True}):
                    with self.assertRaises(ValueError):
                        write(text, **settings)
                app = Path(d)/mode
                save(app, raw, True)
                out = subprocess.check_output([app], input=(folder/"input.tsv").read_bytes(), timeout=4)
                self.assertEqual(out, (folder/"output.tsv").read_bytes())

    def test_largest_table(self):
        raw = gzip.decompress((ROOT/"table/symbols.tsv.gz").read_bytes())
        _, code = write("column 2 | plus 0 | stats")
        with TemporaryDirectory() as d:
            app = Path(d)/"stats"
            save(app, code, True)
            self.assertEqual(subprocess.check_output([app], input=raw, timeout=8),
                             b"395561\t100662124\t2\t31975\n")

    def test_output_domains(self):
        with TemporaryDirectory() as d:
            for mode, want in [("stats", b"0\t0\t-\t-\n"), ("histogram", b"")]:
                _, raw = write("column 1 | plus 0 | "+mode)
                app = Path(d)/mode
                save(app, raw, True)
                self.assertEqual(subprocess.check_output([app], input=b"", timeout=4), want)
            got = subprocess.run([app], input=b"0\n65535\n65536\n", capture_output=True, timeout=4)
            self.assertEqual((got.returncode, got.stdout, got.stderr), (2, b"", b""))

    def test_unrecognized_runtime(self):
        _, code = write("column 3 | at most 12 | histogram")
        for i in (111, 1234, 3020, 4110, 4160, 4377, 4607):
            changed = bytearray(code)
            changed[i] ^= 1
            with self.assertRaises(ValueError):
                describe(changed)
        with self.assertRaises(ValueError):
            write("column 1 | plus 0 | sum", original=True, second=True)


if __name__ == "__main__":
    unittest.main()
