"""Offline regression checks for bounded generation, inference and native I/O."""

from contextlib import contextmanager
from pathlib import Path
import platform
import shutil
import struct
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

import backward
import bits
import bitwriter
import direct
import factory
import learn
from pixels import DOMAIN, OPS, STOP, catalog, native, parse, recipe, split, table
import portable
import proof
import raster


HERE = Path(__file__).resolve().parent
NATIVE = platform.system() == "Linux" and platform.machine() == "x86_64"
SOLAR = bytes(2*min(x, 255-x) for x in DOMAIN)


@contextmanager
def simulate(words):
    def score(params, current, target, step):
        raw = np.frombuffer(words[step], np.uint8)
        return np.repeat(np.where(np.unpackbits(raw)[None, :], 1, -1), len(target), axis=0)
    with patch.object(bits, "predict", score):
        yield


class Language(unittest.TestCase):
    def test_full_raw_alphabet(self):
        self.assertEqual(len(OPS), 30)
        for i in range(len(OPS)):
            self.assertEqual(parse(native((i,)*4)), (i,)*4)
            for j in range(len(OPS)):
                self.assertEqual(parse(native((i, j))), (i, j))
        for bad in (b"\x90", b"\xf6", b"\xc3", b"\xd0\xe8"*5, b"x"*33):
            with self.assertRaises(ValueError):
                parse(bad)
        for seq in ((-1,), (True,), (30,), (1,)*5, "2"):
            with self.assertRaises(ValueError):
                table(seq)

    def test_composition_and_canonicalization(self):
        identity = recipe("invert", "invert")
        self.assertEqual(table(identity), DOMAIN)
        self.assertEqual(catalog(2)[DOMAIN], ())
        self.assertEqual(len(catalog(2)), 637)
        self.assertEqual(len(catalog(3)), 8758)
        a = raster.scalar(recipe("half"))
        b = raster.vector(recipe("plus48", "clear4"))
        both = proof.compose(a, b)
        self.assertEqual(raster.lift(both)[2], bytes(((x//2+48)//16)*16 for x in DOMAIN))
        self.assertNotEqual(raster.lift(both)[2], raster.lift(proof.compose(b, a))[2])
        self.assertEqual(raster.lift(proof.compose(a, raster.lookup(SOLAR)))[2],
                         table(recipe("half")).translate(SOLAR))

    def test_equivalent_functions_stay_in_one_split(self):
        train, test = split()
        self.assertFalse(train.keys() & test.keys())
        self.assertEqual((len(train), len(test)), (70048, 15210))
        self.assertTrue(all(len(v) == 4 and table(v) == k for k, v in test.items()))
        self.assertFalse(catalog(3).keys() & test.keys())

    def test_literal_bodies_and_oracles(self):
        curves = set()
        for name, (hex_body, fn) in direct.CASES.items():
            image, target = direct.literal(name)
            self.assertEqual(bytes(map(fn, DOMAIN)), target)
            self.assertEqual(image[raster.SLOT+2:-1].hex(), hex_body)
            self.assertEqual(raster.lift(image)[2], target)
            curves.add(target)
        self.assertEqual(len(curves), 20)
        with self.assertRaises(ValueError):
            proof.fragment_proposal(native(recipe("invert")), DOMAIN)
        with self.assertRaises(ValueError):
            proof.fragment_proposal(b"\x90", DOMAIN)

    def test_repair(self):
        seq = recipe("clear1", "plus16")
        target = table(recipe("clear1", "plus8"))
        recovered = backward.substitute(seq, target)
        self.assertEqual(table(recovered), target)
        self.assertIsNone(backward.substitute(seq, SOLAR))

    def test_backward_and_nonmonotone_fallback(self):
        for mode in ("neural", "exact"):
            image, receipt = proof.compile_curve(SOLAR, mode)
            self.assertEqual(receipt["method"], "lookup_fallback")
            self.assertEqual(raster.lift(image), ("lookup", None, SOLAR))
            for target in (DOMAIN, bytes(reversed(DOMAIN)), direct.literal("studio")[1]):
                image, receipt = proof.compile_curve(target, mode)
                self.assertEqual(receipt["method"], mode)
                self.assertEqual(raster.lift(image)[2], target)
                self.assertGreater(receipt["candidate_checks"], 0)
        for bad in (b"", DOMAIN[:-1], DOMAIN+b"1", bytearray(DOMAIN)):
            with self.assertRaises(ValueError):
                proof.compile_curve(bad)


class Bits(unittest.TestCase):
    def test_bits_roundtrip(self):
        signs = np.where(bits.BITS, 1, -1)
        for mode in ("raw", "constrained"):
            self.assertEqual(bits.pack(signs, mode), list(bits.WORDS))
        self.assertEqual(bits.WORDS[0][0], 0)  # Leading zero is an instruction byte.

    def test_relation_order_and_conflicts(self):
        response = table(recipe("half"))
        a = bits.relation([response], [response], 1)
        b = bits.relation([response[::-1]], [response[::-1]], 1)
        self.assertTrue(np.array_equal(a, b))
        self.assertEqual(a[0, 512:768].sum(), 128)
        with self.assertRaises(ValueError):
            bits.relation([response], [DOMAIN], 1)

    def test_malformed_and_collapsed_predictions_stay_rejected(self):
        for word, reason in [(b"\xff"*8, "malformed"), (bytes(8), "short"),
                             (bits.WORDS[recipe("half")[0]], "collapsed")]:
            with simulate([word]):
                p, = bitwriter.rollout(None, [DOMAIN[::-1]], "raw")
            self.assertEqual(p.status, reason)
            with self.assertRaises(ValueError):
                bitwriter.accepted(p, DOMAIN[::-1])

    def test_stop_and_raw_preservation(self):
        for seq in [(), recipe("double"), recipe("half", "plus64", "clear4", "double")]:
            slots = [bits.WORDS[i] for i in (*seq, STOP)]
            target = table(seq)
            with simulate(slots):
                p, = bitwriter.rollout(None, [target], "raw")
            self.assertEqual(p.status, "exact")
            self.assertEqual(bitwriter.accepted(p, target), raster.scalar(seq))

    def test_real_decoders(self):
        targets = [DOMAIN, table(recipe("double")), SOLAR]
        model, _ = bits.load()
        for mode in ("raw", "constrained"):
            results = bitwriter.rollout(model, targets, mode)
            self.assertEqual(len(results), len(targets))
            self.assertNotEqual(results[-1].status, "exact")
            if mode == "constrained":
                self.assertNotIn("malformed", {p.status for p in results})
        scores = learn.predict(learn.load()[0], targets)
        self.assertEqual(learn.top(scores, 64).shape, (3, 64, 4))


class Layout(unittest.TestCase):
    def test_header_and_permissions(self):
        seq = recipe("clear2", "plus16", "half")
        images = [raster.scalar(seq), raster.vector(seq)] + [
            portable.emit(a, table(seq)) for a in ("x86_64", "aarch64", "riscv64")]
        for raw in images:
            self.assertEqual(portable.behavior(raw), table(seq))
            n, = struct.unpack_from("<H", raw, 56)
            perm = []
            for i in range(n):
                kind, flags, start, addr, _, size, memory, align = struct.unpack_from(
                    "<IIQQQQQQ", raw, 64+56*i)
                self.assertEqual(start % align, addr % align)
                self.assertLessEqual(start+size, len(raw))
                self.assertEqual(size, memory)
                self.assertNotEqual(flags & 3, 3)
                perm.append((kind, flags))
            self.assertEqual(perm[0], (1, 5))
            self.assertEqual(perm[-1], (0x6474e551, 6))
            if n == 3:
                self.assertEqual(perm[1], (1, 4))

    def test_reject_altered_headers_code_and_trailers(self):
        for raw in [raster.scalar(()), raster.vector(recipe("half")), raster.lookup(DOMAIN),
                    portable.emit("riscv64", DOMAIN), portable.emit("aarch64", DOMAIN)]:
            for i in [0, 18, 68, 96, 255, 256, 300]:
                with self.assertRaises(ValueError):
                    portable.behavior(raw[:i]+bytes([raw[i] ^ 1])+raw[i+1:])
            for bad in (raw[:100], raw[:-1], raw+b"\0"):
                with self.assertRaises(ValueError):
                    portable.behavior(bad)

    def test_retargeting(self):
        for arch in ("x86_64", "riscv64", "aarch64"):
            a = portable.emit(arch, SOLAR)
            b = portable.emit(arch, DOMAIN)
            self.assertEqual(a[:-256], b[:-256])
            self.assertEqual(portable.behavior(a), SOLAR)
        with self.assertRaises(ValueError):
            portable.emit("other", DOMAIN)

    def test_no_overwrite(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"out"
            proof.write_new(path, DOMAIN)
            with self.assertRaises(FileExistsError):
                proof.write_new(path, SOLAR)
            with self.assertRaises(ValueError):
                proof.bounded_file(path, 255)
            self.assertEqual(path.read_bytes(), DOMAIN)


@unittest.skipUnless(NATIVE, "Linux x86-64 native execution")
class Native(unittest.TestCase):
    def test_literal_entire_elf(self):
        path = HERE/"hello-proof-native"
        self.assertEqual(path.read_bytes(), bytes.fromhex((HERE/"hello-proof.hex").read_text()))
        self.assertEqual(path.stat().st_size, 226)
        self.assertEqual(subprocess.check_output([path], timeout=10), b"hello proof\n")

    def test_factory_stream_and_truncation(self):
        emitter = HERE/"proof-factory"
        self.assertEqual(emitter.read_bytes(), factory.IMAGE)
        for tail in (b"", b"x", DOMAIN[:-1]):
            p = subprocess.run([emitter], input=DOMAIN+SOLAR+tail, capture_output=True, timeout=10)
            self.assertEqual(p.stdout, raster.lookup(DOMAIN)+raster.lookup(SOLAR))
            self.assertEqual(p.returncode, int(bool(tail)))
        self.assertEqual(subprocess.check_output([emitter], input=b"", timeout=10), b"")

    def test_vector_word_boundaries_and_write_errors(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"filter"
            for i in range(len(OPS)):
                image = raster.vector((i,))
                path.write_bytes(image)
                path.chmod(0o700)
                proof.verify_process(path, table((i,)), DOMAIN*7)
            if Path("/dev/full").exists():
                with open("/dev/full", "wb") as full:
                    for app in (path, HERE/"proof-factory"):
                        result = subprocess.run([app], input=DOMAIN, stdout=full, timeout=10)
                        self.assertEqual(result.returncode, 1)

    @unittest.skipUnless(shutil.which("gcc"), "optional independent C test")
    def test_lifted_c_matches_all_twenty(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"oracle"
            code, calls, expected = [], [], bytearray()
            for i, name in enumerate(direct.CASES):
                image, target = direct.literal(name)
                for image in (image, raster.lookup(target)):
                    function = f"pixel_{len(code)}"
                    code.append(raster.c_source(image).replace("pixel(", function+"("))
                    calls.append(f"for(int i=0;i<256;i++) putchar({function}(i));")
                    expected.extend(target)
            text = "#include <stdio.h>\n"+"".join(code)+"int main(void){\n"+"\n".join(calls)+"\n}\n"
            subprocess.run(["gcc", "-Wall", "-Werror", "-O2", "-xc", "-", "-o", path],
                           input=text.encode(), check=True, timeout=40)
            self.assertEqual(subprocess.check_output([path], timeout=10), expected)


if __name__ == "__main__":
    unittest.main()
