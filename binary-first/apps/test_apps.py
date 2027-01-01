"""Quick end-to-end checks for the published front ends. Standard library only."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import gzip
import json
import subprocess
import unittest

from batch_apps import output
from language import ROOT, command, choices
import packed_reader
from proof import checked, checked_writer, describe, save
from telemetry import process


class Programs(unittest.TestCase):
    def test_known_requests(self):
        for folder in sorted((ROOT/"examples").iterdir()):
            with self.subTest(folder.name):
                text = (folder/"prompt.txt").read_text().removesuffix("\n")
                info, data = checked(text)
                self.assertEqual(info["target"], folder.name)
                file = "admit.cbpf" if folder.name == "gate" else "app"
                self.assertEqual(data, (folder/file).read_bytes())
                self.assertEqual(describe(data)[1].source(data), (folder/"recovered.c").read_bytes())

    def test_same_kernel_admission(self):
        for coord in choices():
            txt = command("gate", coord).decode()
            info, old = checked(txt)
            new_info, short = checked(txt, True)
            self.assertEqual(info["prompt"], new_info["prompt"])
            self.assertEqual((len(old), len(short)), (152, 80))
            expected = (3 if coord[2] else 6)*(64 if coord[3] else 16)*(32 if coord[4] else 8)
            self.assertEqual(packed_reader.certify(short)[1], expected)

    def test_no_write_for_unsupported_prompts(self):
        for text in ["", "a", "an arbitrary program", "column 1 | times -1 | count",
                     "column 1 | divide 0 | values", "column 1 | plus 1 | sum\n",
                     "column 1 | plus 1 | values\nanother", "column 1 | mod 4294967296 | sum"]:
            with self.assertRaises(ValueError):
                checked(text)

    def test_unrecognized_bytes(self):
        for sample in ("find", "http", "png", "sort", "pipe"):
            data = (ROOT/"examples"/sample/"app").read_bytes()
            for i in (0, 320, 4095, 4160, len(data)-1):
                other = bytearray(data)
                other[i] ^= 1
                with self.assertRaises(ValueError):
                    describe(other)
        with self.assertRaises(ValueError):
            describe(bytes(80))
        short = (ROOT/"compact/admit.cbpf").read_bytes()
        for i in range(8*len(short)):
            other = bytearray(short)
            other[i//8] ^= 1 << (i % 8)
            with self.assertRaises(ValueError):
                packed_reader.certify(other)

    def test_protected_destination(self):
        with TemporaryDirectory() as tmp:
            out = Path(tmp)/"new"
            save(out, b"mine", True)
            self.assertEqual(out.stat().st_mode & 0o777, 0o700)
            with self.assertRaises(FileExistsError):
                save(out, b"unexpected")
            link = Path(tmp)/"indirect"
            link.symlink_to(out)
            with self.assertRaises(FileExistsError):
                save(link, b"unexpected")
            self.assertEqual(out.read_bytes(), b"mine")

    def test_batch_export(self):
        text = (ROOT/"many/prompts.txt").read_bytes()
        dense, sparse = (subprocess.check_output([checked_writer("many/"+w)], input=text, timeout=5)
                         for w in ("proof-dense", "proof-many"))
        self.assertEqual(dense, sparse)
        with TemporaryDirectory() as d:
            out = Path(d)/"new"
            for raw in (sparse[:-1], sparse+bytes(4608), sparse[1:]+b"a"):
                with self.assertRaises(ValueError):
                    output(text, raw, out)
                self.assertFalse(out.exists())
            with self.assertRaises(ValueError):
                output(text.replace(b"128", b"129"), sparse, out)
            self.assertEqual(output(text, sparse, out, True), 4)
            with self.assertRaises(FileExistsError):
                output(text, sparse, out)
            for row in json.loads((out/"manifest.json").read_bytes()):
                app = out/row["file"]
                data = app.read_bytes()
                self.assertEqual(sha256(data).hexdigest(), row["sha256"])
                self.assertEqual(app.with_suffix(".c").read_bytes(), describe(data)[1].source(data))

    def test_error_routing(self):
        log = gzip.decompress((ROOT/"inputs/http.gz").read_bytes())
        expected = b"".join(line for line in log.splitlines(keepends=True)
                            if int(line.split(b'"')[2].split()[0]) >= 400)
        for f in [ROOT/"compact/admit.cbpf", ROOT/"examples/gate/admit.cbpf"]:
            dst = BytesIO()
            self.assertEqual(process(f.read_bytes(), BytesIO(log), dst, True), (16384, 5734))
            self.assertEqual(expected, dst.getvalue())
            result = subprocess.check_output([ROOT/"examples/http/app"], input=dst.getvalue(), timeout=8)
            self.assertEqual(result, b"403,1639,18029,11,11\n404,2457,29484,12,12\n503,1638,19656,12,12\n")
            with self.assertRaises(ValueError):
                process(f.read_bytes(), BytesIO(b"\x00\x02x"), BytesIO())

    def test_no_system_toolchain(self):
        # These processes use an empty environment. The native workers also
        # install their own filter. No shell, compiler or loader is required.
        with TemporaryDirectory() as tmp:
            for key in ("find", "sort", "png", "pipe", "http"):
                folder = ROOT/"examples"/key
                writer = checked_writer("proof-pipe" if key == "pipe" else "proof-apps")
                raw = subprocess.check_output([writer], input=(folder/"prompt.txt").read_bytes(),
                                              cwd=tmp, env={}, timeout=3)
                self.assertEqual(raw, (folder/"app").read_bytes())
                out = Path(tmp)/key
                save(out, raw, True)
                sample = next(folder.glob("input.*")).read_bytes()
                reply = subprocess.check_output([out], input=sample, cwd=tmp, env={}, timeout=5)
                answer = folder/"output.tsv" if key == "pipe" else next(folder.glob("result.*"))
                self.assertEqual(reply, answer.read_bytes())


if __name__ == "__main__":
    unittest.main()
