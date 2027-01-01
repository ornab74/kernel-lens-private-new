"""Small replay of the fitted vector writer, scalar tail and independent reader."""

from itertools import combinations
import json
import unittest

import validate_lanes as study
from validate_lanes import HERE, WORDS, WRITER, child, lanes, machine, review


class Vector(unittest.TestCase):
    def test_fitted_writer(self):
        expected = json.loads((HERE/"model.json").read_bytes())
        self.assertEqual(machine.build(), WRITER.read_bytes())
        self.assertEqual(machine.record(machine.build()), expected)
        self.assertEqual(study.sources(), json.loads(study.RESULT.read_bytes())["sources"])

    def test_identifiable(self):
        for family in ("D", "E", "F", "G"):
            pairs = [(x,y) for k,x,y in lanes.examples() if k == family]
            rule = lanes.fit(family, pairs)
            self.assertEqual(rule.varying, 1)
            for bit in range(8):
                self.assertEqual(rule.bits.count(bit), 4)
            for subset in combinations(pairs, 3):
                with self.assertRaises(ValueError):
                    lanes.fit(family, subset)

    def test_unsupported_transformation(self):
        inputs = [x for k,x,y in lanes.examples() if k == "D"]
        for bad in ([(x, bytes([255-x[1]])) for x in inputs],
                    [(x, bytes([1])) for x in (b"\x01\x01", b"\x02\x02")],
                    [(b"\x04", b"\x01"), (b"\x04", b"\x03")]):
            with self.assertRaises(ValueError):
                lanes.fit("bad", bad)

    def test_exhaustive_words(self):
        count = 0
        for steps in study.single():
            scalar, vector = (review.construct(steps, wide) for wide in (False, True))
            self.assertEqual(lanes.vector(scalar), vector)
            self.assertEqual(review.decode(vector), (steps, True))
            count += 1
        self.assertEqual(count, 1027)

    def test_length_limits(self):
        for steps, lengths in (((), (515,777)), ((("sub", 255),)*4, (547,849)),
                               ((("halve", None),)*4, (523,869))):
            scalar = review.construct(steps, False)
            vector = review.construct(steps, True)
            self.assertEqual((len(scalar),len(vector)), lengths)
            self.assertEqual(child(WRITER,scalar), (0,vector))
            self.assertEqual(child(WRITER,vector), (2,b""))
        five = b"\xf6\xd0"*5
        with self.assertRaises(ValueError):
            lanes.scalar(five)

    def test_prompt_to_vector(self):
        prompt = (WORDS/"example.txt").read_bytes()
        status, raw = child(WORDS/"proof-words", prompt)
        self.assertEqual(status, 0)
        expected = (HERE/"example-vector").read_bytes()
        self.assertEqual(child(WRITER,raw), (0,expected))
        self.assertEqual(review.source(expected), (HERE/"pixel.c").read_text())
        data = study.DOMAIN*17+study.DOMAIN[:15]
        self.assertEqual(child(HERE/"example-vector",data),
                         (0,data.translate((WORDS/"expected.u8").read_bytes())))

    def test_one_edit_five_positions(self):
        def make(n):
            return lanes.vector(review.construct((("halve",None),("add",n),("invert",None)), False))
        original, changed = make(37), make(165)
        edits = [(i,a^b) for i,(a,b) in enumerate(zip(original, changed)) if a != b]
        self.assertEqual(edits, [(i,128) for i in (517,796,797,798,799)])
        for i in range(len(original)):
            flipped = original[:i]+bytes([original[i]^1])+original[i+1:]
            with self.assertRaises(ValueError):
                review.decode(flipped)


if __name__ == "__main__":
    unittest.main()
