"""Check semantic counterexamples, representation limits and state across stream reads."""

import os
from pathlib import Path
import select
import subprocess
import unittest

from machines import ALPHABET, Machine, NAMES, answer, compare, infer, learn, reference
from writer import decode, emit, sealed, source


EXAMPLES = Path(__file__).resolve().parent/"examples"


class StreamTests(unittest.TestCase):
    def test_wrong_one_state(self):
        wrong = Machine((tuple((0, 10 if x == 13 else x) for x in ALPHABET),))
        witness, _, _ = compare(wrong.step, lambda s, x: reference("lines", s, x))
        self.assertEqual(witness, b"\r\n")
        self.assertEqual(wrong.run(witness), b"\n\n")
        self.assertEqual(answer("lines", witness), b"\n")

    def test_equivalence(self):
        for name, count in zip(NAMES, (2, 2, 4)):
            model, labels = infer(name)
            self.assertEqual(len(model.rows), count)
            self.assertEqual(len(set(labels["access"])), count)
            witness, _, _ = compare(model.step, lambda s, x: reference(name, s, x))
            self.assertIsNone(witness)
            decoded = decode((EXAMPLES/name).read_bytes())
            self.assertEqual(decoded, model)
            self.assertEqual(source(emit(decoded)), (EXAMPLES/(name+".c")).read_text())

    def test_invalid_machine(self):
        with self.assertRaises(ValueError):
            Machine((((0, 0),),))
        with self.assertRaises(ValueError):
            Machine((tuple((1, x) for x in ALPHABET),))
        with self.assertRaises(ValueError):
            learn(lambda w: w+w, lambda m: None)
        with self.assertRaises(ValueError):
            learn(lambda w: w, lambda m: b"not-a-difference")

    def test_no_unknown_layout(self):
        for name in NAMES:
            data = emit(infer(name)[0])
            for raw in (data[:20], data[:-1], data+b"x", bytes(4097)):
                with self.assertRaises(ValueError):
                    decode(raw)
            for pos in (0, 64, 81, 256, 300, 511, 512, 516, 518, 521):
                bad = data[:pos]+bytes([data[pos] ^ 1])+data[pos+1:]
                with self.assertRaises(ValueError):
                    decode(bad)

    def test_distinct_machine_code(self):
        bodies = [(EXAMPLES/name).read_bytes()[512:] for name in NAMES]
        self.assertEqual(len(set(bodies)), 3)
        self.assertEqual(len(set(data[:4] for data in bodies)), 1)
        da = decode((EXAMPLES/"paragraphs").read_bytes())
        self.assertEqual(da.run(b"\r\n\r\n\n\n"), b"\n\n")

    def test_forced_separate_reads(self):
        # Wait for each output on a pipe before supplying the next input. This
        # forces a new read independently of the host's pipe buffer capacity.
        for name, chunks in [
                ("lines", [b"A\r", b"\nB\r", b"\nC"]),
                ("spaces", [b"A ", b"\tB ", b" C"]),
                ("paragraphs", [b"A\r", b"\n\r", b"\n\n\nB"])]:
            path = EXAMPLES/name
            self.assertEqual(path.read_bytes(), sealed(name)[0])
            with subprocess.Popen([path], stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0) as child:
                given, received = b"", b""
                try:
                    for chunk in chunks:
                        child.stdin.write(chunk)
                        given += chunk
                        expected = answer(name, given)
                        self.assertTrue(select.select([child.stdout], [], [], 6)[0], name)
                        received += os.read(child.stdout.fileno(), 256)
                        self.assertEqual(received, expected)
                    child.stdin.close()
                    self.assertEqual(child.wait(timeout=6), 0)
                    self.assertEqual(child.stdout.read(), b"")
                finally:
                    if child.poll() is None:
                        child.kill()
                        child.wait()

    @unittest.skipUnless(Path("/dev/full").exists(), "requires Linux /dev/full")
    def test_write_failure(self):
        with open("/dev/full", "wb") as full:
            for name in NAMES:
                path = EXAMPLES/name
                self.assertEqual(path.read_bytes(), sealed(name)[0])
                self.assertEqual(subprocess.run([path], input=b"text", stdout=full, timeout=8).returncode, 1)


if __name__ == "__main__":
    unittest.main()
