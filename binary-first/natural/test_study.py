"""Integrity and stopping tests. These use toy inputs and mock metadata, never scored requests."""
from copy import deepcopy
import unittest
from unittest.mock import patch

from local import payload, SEED, TEMPERATURES
from model import FINGERPRINT
from session import next_request, screen
from study.collect import spec, verify
from study.evaluate import summarize, trial

PROMPT = "Return the number of bytes on standard input, with a newline."
VISIBLE = [(b"hello",(0,b"5\n")), (b"abcde",(0,b"5\n"))]
CASES = [("visible-0",*VISIBLE[0]), ("visible-1",*VISIBLE[1]), ("other", b"ab", (0,b"2\n"))]


def proposal(text, previous=()):
    i = len(previous)
    info, _ = payload(PROMPT, next_request(previous, VISIBLE), SEED+i, TEMPERATURES[i])
    model = dict(**info, text=text, engine="local", fingerprint=FINGERPRINT, finish="stop", elapsed_ns=10,
                 usage=dict(prompt_tokens=12,completion_tokens=1,total_tokens=13))
    return dict(model=model, index=i+1, outcome=screen(text, VISIBLE)[0])


class StudyTest(unittest.TestCase):
    def test_missing_case(self):
        fixed = proposal("PROGRAM\nprint(5)\nnl()\nEND")
        report, detail, _ = trial(fixed, CASES)
        self.assertEqual((report["visible"], report["solved"], report["passed"]), ("MATCH",False,2))
        self.assertFalse(detail["other"]["ok"])
        self.assertEqual(report["failure"]["label"], "other")
        tables = summarize({"toy":dict(group="original", attempts=[report])})
        self.assertEqual(tables["original"]["first"]["visible_pass_only"], 1)
        self.assertEqual(tables["original"]["final"]["solved"], 0)

    def test_repaired(self):
        first = proposal("PROGRAM\nprint(0)\nEND")
        second = proposal("PROGRAM\nprint(size())\nnl()\nEND", [first])
        verify(first, PROMPT, 0, [], VISIBLE)
        verify(second, PROMPT, 1, [first], VISIBLE)
        a = trial(first, CASES)[0]
        b = trial(second, CASES)[0]
        self.assertEqual([a["ran"], b["ran"]], [3,3])
        table = summarize({"mock":dict(group="paraphrase", attempts=[a,b])})["paraphrase"]
        self.assertEqual((table["first"]["solved"], table["final"]["solved"]), (0,1))
        for attribute in ("payload", "text", "engine", "fingerprint", "guide", "request"):
            bad = deepcopy(second)
            bad["model"][attribute] = "bad value"
            with self.assertRaises(ValueError):
                verify(bad, PROMPT, 1, [first], VISIBLE)
        with self.assertRaises(ValueError):
            verify(second, PROMPT, 1, [proposal("bad output")], VISIBLE)
        with self.assertRaises(ValueError):
            verify(second, PROMPT, 1, [first], VISIBLE[::-1])

    def test_no_program(self):
        for text in ("CLARIFY", "UNSUPPORTED", "bad answer"):
            record = proposal(text)
            with patch("study.evaluate.run") as execute:
                report, detail, program = trial(record, CASES)
                execute.assert_not_called()
            self.assertFalse(report["solved"])
            self.assertEqual(report["ran"], 0)
            self.assertEqual(report["assigned"], len(CASES))
            self.assertIsNone(program)

    def test_panel(self):
        plan = spec()
        self.assertEqual(len(plan["requests"]), 26)
        self.assertEqual(len(set(e["first_payload"] for e in plan["requests"])), 26)
        self.assertFalse(plan["constrained"])
        for req in plan["requests"]:
            self.assertEqual(req["max_attempts"], 1 if req["group"] == "negative" else 3)
            self.assertEqual(len(req["visible"]), 0 if req["group"] == "negative" else 2)


if __name__ == "__main__":
    unittest.main()
