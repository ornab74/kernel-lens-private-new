"""Repetition accounting tests. No emulation or performance labels required."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from hyperscale.repeatability import study
from hyperscale.unseen.records import pack, write_or_verify


def series():
    return [{**r, "trial": str(i), "passed": True, "timeout": False, "rcu_stall": False,
             "boot_marker": True, "host_seconds": 70.} for i, r in enumerate(study.schedule())]


class RepetitionTests(unittest.TestCase):
    def test_first_position_balanced_and_paired(self):
        plan = study.registration()
        rows = plan["schedule"]
        self.assertEqual(len(rows), 60)
        self.assertEqual(sum(r["build"] == "reference" for r in rows[::2]), 15)
        for i in range(0, 60, 2):
            self.assertEqual(rows[i]["pair"], rows[i+1]["pair"])
            self.assertNotEqual(rows[i]["build"], rows[i+1]["build"])

    def test_missing_boot_is_counted(self):
        rows = series()
        row = next(r for r in rows if r["build"] == "digits-bf")
        row.update(passed=False, timeout=True, rcu_stall=True, boot_marker=False)
        summary = study.summarize(rows)
        self.assertEqual(summary["reference_then_changed"], {"pass/pass": 29, "pass/fail": 1})
        self.assertIsNone(summary["subjects"]["digits-bf"]["iid_upper95_if_no_failure"])
        self.assertEqual(summary["subjects"]["digits-bf"]["missing_boot_marker"], 1)
        self.assertAlmostEqual(summary["subjects"]["reference"]["iid_upper95_if_no_failure"],
                               .095034, places=5)
        with self.assertRaisesRegex(ValueError, "incomplete"):
            study.summarize(rows[:-1])
        rows[1]["trial"] = rows[0]["trial"]
        with self.assertRaisesRegex(ValueError, "repeated"):
            study.summarize(rows)

    def test_failed_guest_cannot_pass(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder/"serial.txt").write_text("[ 25] rcu: INFO: rcu_preempt detected stalls on CPUs/tasks:\n")
            write_or_verify(folder/"failure.json", {"returncode": 1, "driver_seconds": 241,
                                                    "timeout": True})
            row = study.schedule()[0]
            raw = pack(row, folder, ("serial.txt", "failure.json"))
            result = study.inspect(raw, row, "f"*64)
            self.assertTrue(result["rcu_stall"] and result["timeout"])
            self.assertFalse(result["passed"] or result["boot_marker"])
            with self.assertRaisesRegex(ValueError, "assignment"):
                study.inspect(raw, study.schedule()[1], "f"*64)
