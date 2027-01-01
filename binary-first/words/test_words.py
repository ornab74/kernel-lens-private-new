from itertools import combinations
import unittest

import fit
import readback
import validate_words as study


class Words(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = fit.train()

    def test_probes(self):
        def signatures(ns):
            return {tuple(((n | 256) >> i) & 1 for n in ns) for i in range(10)}
        self.assertEqual(len(signatures(fit.PROBES)), 10)
        for three in combinations(fit.PROBES, 3):
            self.assertLess(len(signatures(three)), 10)
            self.assertIsNone(fit.infer([(n, readback.body("add", n)) for n in three]))

    def test_all_fields(self):
        # Independently derived encoding constraints. Check all 64 output columns.
        for op, names in study.VERBS.items():
            has_operand = op in ("add", "subtract")
            word = readback.body(op, 85 if has_operand else None)
            bits = int.from_bytes(word, "little")
            expected = bytes((i-8 if has_operand and 8 <= i < 16 else
                              fit.ON if bits >> i & 1 else fit.OFF) for i in range(64))
            for name in names:
                self.assertEqual(fit.Field(len(word), has_operand, expected), self.model[name])

    def test_prompt(self):
        prompt = b"HaLvE  the \tbrightness\nTHEN add 37 THEN invert "
        raw = bytes.fromhex("d0e8042519d208d0f6d0")
        self.assertEqual(fit.predict(self.model, prompt), raw)
        self.assertEqual(study.write_prompt(prompt), (0, fit.image(raw)))
        self.assertEqual(readback.decode(fit.image(raw)), (("halve", None), ("add", 37), ("invert", None)))

    def test_reject(self):
        self.assertGreater(study.boundaries(self.model)["refused_with_empty_output"], 256)
        for raw in (b"", b"\xf6", b"\xd0\xe8"*5, b"\x04\0\x19\xd2\x08\xd0", bytes(33)):
            with self.assertRaises(ValueError):
                fit.image(raw)

    def test_recognition(self):
        file = fit.image(readback.body("invert"))
        for i in range(len(file)):
            damaged = file[:i]+bytes([file[i]^1])+file[i+1:]
            with self.assertRaises(ValueError):
                readback.decode(damaged)
        for damaged in (file[1:], file+b"\0", file[:-1], b""):
            with self.assertRaises(ValueError):
                readback.decode(damaged)


if __name__ == "__main__":
    unittest.main()
