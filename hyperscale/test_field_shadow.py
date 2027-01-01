"""No VM or compiled kernel needed to test the offline release boundary."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
import zipfile

from hyperscale.shadow import drill, monitor, package, qualify, reader


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.out = Path(folder.name)
        self.image = self.out/"example"
        self.image.write_bytes(b"fixture bytes")
        self.sha = reader.identity(self.image)
        m = {"failed_checks": ["failed_target"], "unit": 1, "scale": 10,
             "rates": {"a/f": -10, "a*b/f": 5, "b/g": -20}, "lock_sha256": "id",
             "multipliers": {"a/f": 1, "a*b/f": 1, "b/g": 1},
             "historical_width_pp": 4, "jobs": {"standard": {
                 "foo": {"count": [100, 1], "features": {"f": 4, "g": 1}},
                 "bar": {"count": [200, 2], "features": {"f": 0, "g": 1},
                         "multipliers": {"a/f": 1, "a*b/f": 1, "b/g": 2}}}}}
        lock = reader.signature({"change_pct": -4., "jobs_pct": {"foo": -4., "bar": -4.}})
        entry = {"release": "fixture", "name": "both", "components": ["a", "b"], "model": "v",
                 "verified_panels": {"standard": lock}}
        self.data = {**reader.BASE, "images": {self.sha: entry}, "models": {"v": m}}
        self.outfile = self.out/"reader.pyz"
        raw, self.token = package.package(self.data)
        self.outfile.write_bytes(raw)

    def invoke(self, code, *args):
        result = subprocess.run([sys.executable, "-I", "-S", self.outfile, *args],
                                capture_output=True, cwd=self.out)
        self.assertEqual(result.returncode, code, result.stderr)
        value = json.loads(result.stdout)
        self.assertFalse(value["production_authorized"])
        self.assertTrue(value["measurement_required"])
        return value

    def test_exact_solve_and_active_components(self):
        expected = reader.projection(self.data["models"]["v"], "standard", ("a",))
        self.assertEqual(expected["change_pct"], -2.)
        self.assertEqual(expected["term_instructions"], {"a": -4.})
        request = self.invoke(0, "--image", self.image, "--research", "--jobs")
        self.assertEqual(request["status"], "research_only")
        self.assertEqual(request["change_pct"], -4.)
        self.assertEqual(request["band_direction"], "withheld")
        self.assertEqual(request["term_instructions"], {"a": -4., "a*b": 2., "b": -6.})
        self.assertEqual(request["bundle_id"], self.token)

    def test_withdraw_then_restore_exact_reader(self):
        proof = qualify.checks(self.outfile, self.data, self.image)
        self.assertTrue(proof["repeat_identical"])
        self.assertEqual(proof["withdrawn"], "operator_disabled")
        self.assertEqual(qualify.stats(list(range(1, 21)))["p95_ms"], 19/1e6)

    def test_portable_adjustment_counts_each_group_once(self):
        m = self.data["models"]["v"]
        m["rates"]["a/g"] = -10
        m["multipliers"]["a/g"] = 1
        m["jobs"]["standard"]["bar"]["multipliers"]["a/g"] = 1
        m["residuals"] = {"standard": {
            "field_weight": [1, 2], "half_width_pp": .125,
            "jobs": {j: {"a": "1.25", "b": "-0.25", "a*b": "0.5"} for j in ("foo", "bar")}}}
        result = reader.projection(m, "standard", ("a", "b"))
        self.assertEqual(result["term_instructions"], {"a": -.5, "a*b": 2., "b": -3.5})
        self.assertEqual(result["jobs_pct"], {"foo": -1., "bar": -1.})
        self.assertEqual(result["change_pct"], -1.)
        self.data["images"][self.sha]["verified_panels"]["standard"] = reader.signature(result)
        value = reader.request(self.data, self.sha, "standard", research=True)
        self.assertEqual(value["historical_band_pct"], [-1.125, -.875])
        m["residuals"]["standard"]["field_weight"] = [9, 8]
        with self.assertRaisesRegex(ValueError, "prior_weight"):
            reader.projection(m, "standard", ("a", "b"))

    def test_closed_by_default_and_unknown_images(self):
        declined = self.invoke(3, "--image", self.image)
        self.assertEqual(declined["reason"], "missed_study_targets")
        self.assertNotIn("change_pct", declined)
        wrong = self.invoke(3, "--image", self.image, "--panel", "postgres", "--research")
        self.assertEqual(wrong["reason"], "unmeasured_combination")
        self.image.write_bytes(b"different")
        self.assertEqual(self.invoke(3, "--image", self.image, "--research")["reason"],
                         "unknown_image")
        alias = self.out/"symlink"
        alias.symlink_to(self.image)
        self.invoke(4, "--image", alias)
        with self.image.open("wb") as f:
            f.truncate(reader.MAX_IMAGE+1)
        self.invoke(4, "--image", self.image)

    def test_standalone_without_installed_packages(self):
        self.assertEqual(self.invoke(0, "--self-test")["job_estimates"], 2)
        self.assertIn(self.sha, self.invoke(0, "--list")["images"])
        raw, token = package.package(json.loads(reader.encode(self.data)))
        self.assertEqual(self.token, token)
        self.assertEqual(raw, self.outfile.read_bytes())
        self.assertEqual(self.data, reader.load(self.outfile, token))
        with self.assertRaisesRegex(ValueError, "checksum"):
            reader.load(self.outfile, "different")
        with zipfile.ZipFile(self.outfile, "a") as archive:
            archive.writestr("extra", "unexpected")
        self.invoke(4, "--self-test")

    def test_shadow_and_locked_prediction_mismatch(self):
        self.data["models"]["v"]["failed_checks"] = []
        reply = reader.request(self.data, self.sha, "standard")
        self.assertEqual(reply["status"], "lab_shadow")
        self.assertFalse(reply["production_authorized"])
        self.data["models"]["v"]["rates"]["a/f"] -= 1
        with self.assertRaisesRegex(ValueError, "match_lock"):
            reader.self_test(self.data)

    def test_monitor_independent_counts_and_alerts(self):
        forecast = reader.request(self.data, self.sha, "standard", research=True, details=True)
        ctrl = {"foo": 1000, "bar": 1000}
        candidate = {"foo": 1100, "bar": 1120}
        result = monitor.diagnostics(forecast, ctrl, candidate)
        self.assertEqual(result["measured_pct"], 11)
        self.assertEqual(result["error_pp"], 15)
        self.assertEqual(result["largest_job_error"], {"job": "bar", "pp": 16})
        self.assertEqual(len(result["alerts"]), 4)
        self.assertFalse(result["production_authorized"])
        same = monitor.diagnostics({**forecast, "failed_checks": []}, ctrl,
                                   {"foo": 960, "bar": 960})
        self.assertEqual(same["alerts"], [])
        self.assertEqual(same["status"], "recorded")
        with self.assertRaisesRegex(ValueError, "unaligned"):
            monitor.diagnostics(forecast, ctrl, {"foo": 960})

    def test_exercise_is_balanced_and_only_requests_covered_images(self):
        paths = set()
        pairs = set()
        for rows in drill.pairs():
            v, p = rows[0]["release"], rows[0]["panel"]
            self.assertEqual({(r["release"], r["panel"]) for r in rows}, {(v, p)})
            self.assertEqual({r["slot"] for r in rows}, {1, 2})
            self.assertEqual({r["build"] for r in rows}, {"reference", drill.SUBJECTS[v]})
            if v == drill.forward.RELEASE:
                schedule = drill.forward.schedule(p)
            elif v == drill.transport.RELEASE:
                schedule = drill.transport.schedule(p)
            else:
                schedule = drill.design.schedule(v, p)
            self.assertIn(drill.SUBJECTS[v], {r["build"] for r in schedule})
            paths.update(drill.path_for(self.out, r) for r in rows)
            pairs.add((v, p))
        self.assertEqual(len(paths), 32)
        self.assertEqual(len(pairs), 16)


if __name__ == "__main__":
    unittest.main()
