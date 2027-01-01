"""Regression tests for conditional prediction and both freestanding native writers."""

from hashlib import sha256
from pathlib import Path
import platform
from struct import unpack_from
import subprocess
from tempfile import TemporaryDirectory
import unittest

import numpy as np

import bits
import brain
import causal
import direct
import join
from pixels import DOMAIN, STEPS
import proof
import raster
from validate_join import build_check


HERE = Path(__file__).resolve().parent
EXAMPLE = HERE/"example"
NATIVE = platform.system() == "Linux" and platform.machine() == "x86_64"


class NeuralTests(unittest.TestCase):
    def test_no_future_bits(self):
        (enc, layer), metadata = causal.load()
        self.assertEqual(metadata["code"], causal.provenance())
        m, s, w, a, c, b, d = layer
        self.assertFalse(a[~causal.READ].any())
        self.assertFalse(b[~causal.SEND].any())
        # An input bit must have no path through a hidden unit to itself or an earlier bit.
        path = (a != 0).astype(int) @ (b != 0).astype(int)
        self.assertFalse(np.tril(path).any())
        y = [direct.literal(name)[1] for name in direct.CASES]
        hidden = causal.encode(enc, bits.relation([DOMAIN]*len(y), y, 0))
        words = causal.generate(hidden, layer)
        packed = np.frombuffer(b"".join(words), np.uint8).reshape(len(y), 8)
        expected = np.unpackbits(packed, axis=1)
        signs = 2*expected.astype(float)-1
        # Teacher-forcing with its own emitted words must reproduce every bit.
        out = np.maximum((hidden-m)/s@w+signs@a+c, 0)@b+d
        self.assertTrue(np.array_equal(expected, np.rint(out*1e6) > 0))

    def test_example(self):
        y = (EXAMPLE/"response.u8").read_bytes()
        raw = (EXAMPLE/"predicted").read_bytes()
        self.assertEqual((EXAMPLE/"ramp.u8").read_bytes(), DOMAIN)
        answer, = causal.rollout(causal.load()[0], [y])
        self.assertEqual(causal.accepted(answer, y), raw)
        self.assertEqual(raster.c_source(raw), (EXAMPLE/"pixel.c").read_text())
        self.assertEqual(y, bytes(min(127, 2*x+4) for x in DOMAIN))
        self.assertEqual(raw[514:-1], bytes.fromhex("00c019d208d000c019d208d0040819d208d0d0e8"))

    def test_fixed_layout(self):
        for raw in (join.build(), brain.build()):
            self.assertEqual(unpack_from("<HH", raw, 16), (2, 62))
            self.assertEqual(unpack_from("<H", raw, 56)[0], 4)
            last = 0
            for i, perm in enumerate([5, 4, 6, 6]):
                typ, flags, pos, va, _, file_bytes, mem, align = unpack_from("<IIQQQQQQ", raw, 64+56*i)
                self.assertEqual(flags, perm)
                self.assertEqual(typ, 1 if i < 3 else 0x6474e551)
                self.assertLessEqual(pos+file_bytes, len(raw))
                self.assertLessEqual(file_bytes, mem)
                self.assertEqual(pos % align, va % align)
                if i < 3:
                    self.assertGreaterEqual(va, last)
                    last = va+mem
            self.assertLessEqual(brain.OUTPUT+raster.SLOT+STEPS*8+3, last)
            self.assertLessEqual(join.DEST+4352, last)

    def test_join_index(self):
        build_check(join.PROGRAM.read_bytes())
        self.assertEqual(join.ROWS, 637)
        self.assertEqual(len(join.PROBES), 5)


@unittest.skipUnless(NATIVE, "needs Linux x86-64")
class ProcessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if brain.build() != brain.PROGRAM.read_bytes() or join.build() != join.PROGRAM.read_bytes():
            raise RuntimeError("Unexpected native files")

    def test_bad_lengths(self):
        for app in (brain.PROGRAM, join.PROGRAM):
            for n in (0, 1, 7, 253, 255, 257, 511, 512, 4096):
                p = subprocess.run([app], input=bytes(n), capture_output=True, timeout=10, env={})
                self.assertEqual((p.returncode, p.stdout, p.stderr), (1, b"", b""))

    def test_legal_requests_and_rejections(self):
        curves = [direct.literal(name)[1] for name in direct.CASES]
        accepted = []
        with TemporaryDirectory() as tmp:
            exe = Path(tmp)/"result"
            for y, gen in zip(curves, causal.rollout(causal.load()[0], curves), strict=True):
                p = subprocess.run([brain.PROGRAM], input=y, capture_output=True, timeout=10, env={})
                if gen.status == "exact":
                    self.assertEqual((p.returncode, p.stdout), (0, causal.accepted(gen, y)))
                    accepted.append(y)
                else:
                    self.assertEqual((p.returncode, p.stdout), (2, b""))
                raw = subprocess.check_output([join.PROGRAM], input=y, timeout=10, env={})
                kind, _, response = raster.lift(raw)
                self.assertEqual((kind, response), ("scalar", y))
                exe.write_bytes(raw)
                exe.chmod(0o700)
                proof.verify_process(exe, y)
        self.assertGreater(len(accepted), 0)
        self.assertLess(len(accepted), len(curves))

    def test_nonmonotone_requests(self):
        for i in range(16):
            y = b"".join(sha256(bytes([i, k])).digest() for k in range(8))
            result = subprocess.run([brain.PROGRAM], input=y, capture_output=True, timeout=10, env={})
            self.assertEqual((result.returncode, result.stdout), (2, b""))
            self.assertEqual(subprocess.check_output([join.PROGRAM], input=y, timeout=10, env={}),
                             raster.lookup(y))

    @unittest.skipUnless(Path("/dev/full").exists(), "requires Linux /dev/full")
    def test_write_error(self):
        target = (EXAMPLE/"response.u8").read_bytes()
        for path in (brain.PROGRAM, join.PROGRAM):
            with open("/dev/full", "wb") as full:
                p = subprocess.run([path], input=target, stdout=full, timeout=10)
            self.assertEqual(p.returncode, 1)


if __name__ == "__main__":
    unittest.main()
