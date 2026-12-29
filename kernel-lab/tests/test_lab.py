# SPDX-License-Identifier: GPL-2.0-only
"""Offline integrity, falsification, scope and traceability checks."""

import base64
import csv
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "tools"))
import fields  # noqa: E402


def sha(file):
    return hashlib.sha256((root / file).read_bytes()).hexdigest()


def obj(file):
    return json.loads((root / file).read_text())


def rows(file):
    with (root / file).open() as f:
        return list(csv.DictReader(f))


class Lab(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = json.loads(gzip.decompress((root / "catalog/index.json.gz").read_bytes()))
        cls.a = rows("results/audit.csv")
        cls.f = rows("results/fresh.csv")
        cls.shapes = rows("results/fields.csv")

    def test_mappings(self):
        d = self.catalog
        self.assertEqual(d["config"], sha("config/x86_64.config"))
        self.assertEqual(len(d["builds"]), 9)
        hashes = []
        for name, meta in d["builds"].items():
            self.assertTrue(0 < meta["mapped"] <= meta["scanned"])
            for item in ("sort.o", "bzImage"):
                self.assertEqual(sha("bin/" + name + "/" + item), meta["binary"][item])
            hashes.extend(meta["binary"].values())
            src = root / "src" / (meta["variant"] + ".c")
            self.assertEqual(sha(src), d["files"][meta["sortFile"]][1])
            self.assertEqual(
                src.read_text().splitlines(), d["sources"][meta["variant"]].splitlines()
            )
            entries = [d["records"][j] for j in meta["entries"]]
            self.assertEqual(len([r for r in entries if r[6] == "entry"]), meta["mapped"])
            self.assertIn("sort_r", [r[0] for r in entries if r[1] == meta["sortFile"]])
            self.assertTrue(
                any(
                    r[0] == "start_kernel" and d["files"][r[1]][0] == "init/main.c"
                    for r in entries
                )
            )
            if meta["variant"] in ("adaptive", "targeted"):
                self.assertTrue(any(r[0] == "sort_one_run" for r in entries))
            else:
                self.assertFalse(any(r[0] == "sort_one_run" for r in entries))
        self.assertEqual(len(hashes), len(set(hashes)))

    def test_complete_sources(self):
        d = self.catalog
        for (_, digest), content in zip(d["files"], d["fullText"], strict=True):
            self.assertEqual(hashlib.sha256(content.encode()).hexdigest(), digest)
        lines = [s.splitlines() for s in d["fullText"]]
        for name, fid, number, dwarf, first, snippet, kind, size in d["records"]:
            self.assertEqual("\n".join(lines[fid][first - 1 : number + 8]), snippet)
        with tempfile.TemporaryDirectory() as temp:
            dest = Path(temp) / "file.c"
            for name in ("targeted", "original"):
                cmd = [
                    "node",
                    "ask.js",
                    "--binary",
                    f"bin/{name}/bzImage",
                    "--extract",
                    "sort_r",
                    "--out",
                    dest,
                ]
                subprocess.run(cmd, cwd=root, stdout=subprocess.DEVNULL, check=True)
                self.assertNotEqual(
                    subprocess.run(cmd, cwd=root, capture_output=True).returncode, 0
                )
                self.assertEqual(dest.read_bytes(), (root / "src" / (name + ".c")).read_bytes())
                dest.unlink()

    def test_routing(self):
        rules = obj("results/policy.json")
        decision = obj("results/routing.json")
        cases = rows("results/routing.csv")
        self.assertEqual(sha("results/policy.json"), decision["policy_sha"])
        self.assertEqual(
            len({r["rank_signature"] for r in cases + self.f + self.shapes}), 26570
        )
        for row in cases:
            switch = rules.get(row["family"], {}).get("use_hint", False)
            self.assertEqual(row["route"], "hint" if switch else "ordinary")
            self.assertEqual(row["routed"], row["hinted" if switch else "ordinary"])
        for column, k in [("routed", "routed"), ("hinted", "always")]:
            self.assertEqual(sum(int(r[column]) for r in cases), decision[k]["total"])
            self.assertEqual(
                sum(int(r[column]) > int(r["ordinary"]) for r in cases),
                decision[k]["regressed"],
            )
        for row in rows("results/archive.csv"):
            self.assertEqual(row["ordinary"], row["baseline"])
            self.assertEqual(row["hinted"], row["adaptive"])

    def test_guests(self):
        logs = fields.all_logs(self.catalog["builds"])
        fields.check_controls(logs)
        for a, b in (
            ("original", "control_o2"),
            ("monotone", "confirm_o2"),
            ("adaptive", "adaptive_o2"),
            ("original", "targeted"),
        ):
            self.assertEqual(logs[a], logs[b])
        raw = (root / "logs/targeted.txt").read_text()
        self.assertRegex(raw, r"ok \d+ sort_hint_evidence")
        self.assertEqual(
            [s[9:] for s in raw.splitlines() if s.startswith("SORTHINT ")],
            [
                s[8:]
                for s in (root / "logs/adaptive.txt").read_text().splitlines()
                if s.startswith("SORTLAB ")
            ],
        )
        for name in ("original", "adaptive"):
            for f in (root / "logs/profile").glob(name + "*.txt"):
                self.assertEqual(fields.read_log(f), logs[name])
                self.assertEqual(f.read_text().count("SORTBOOT "), 1)

    def test_refuse_incomplete(self):
        before = (root / "logs/original.txt").read_text()
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "corrupt.log"
            for s in (
                before.replace("ok 1 lib_sort", "not ok 1 lib_sort"),
                before.replace("SORTLAB 0 32 ", "removed ", 1),
                before + "\nSORTLAB 0 32 20 20 20 20\n",
            ):
                p.write_text(s)
                with self.assertRaises(ValueError):
                    fields.read_log(p)

    def test_controls(self):
        data = fields.all_logs()
        data["ascending"][0, 32] = (31, 40, 123, 123)
        with self.assertRaises(ValueError):
            fields.check_controls(data)

    def test_forecasts_sealed(self):
        for f in ("results/freeze.json", "results/fresh_lock.json"):
            for name, hex_digest in obj(f).items():
                self.assertEqual(sha(name), hex_digest)
        for row, frozen in zip(self.a, rows("results/frozen.csv"), strict=True):
            self.assertEqual(row["forecast"], frozen["ratio"])
        for row, frozen in zip(self.f, rows("results/fresh_frozen.csv"), strict=True):
            for k, v in frozen.items():
                self.assertEqual(row[k], v)

    def test_splits(self):
        a = [r for r in self.a if r["status"] == "audit"]
        q = [r for r in self.a if r["status"] == "queried"]
        self.assertEqual((len(a), len(q), len(self.f)), (8285, 128, 8285))
        self.assertTrue(all(int(r["id"]) < 1715 for r in q))
        self.assertTrue(all(int(r["id"]) >= 1715 for r in a))
        self.assertEqual(len({r["rank_signature"] for r in self.shapes + self.f}), 18285)
        donors = {int(r["id"]) for r in q}
        for r in a + self.f:
            self.assertIn(int(r["largest_donor"]), donors)
            self.assertTrue(0 < float(r["weight"]) <= 1)
        self.assertEqual(len([r for r in self.f if r["cohort"] == "challenge"]), 1285)
        self.assertFalse(
            {r["family"] for r in self.a}
            & {r["family"] for r in self.f if r["cohort"] == "challenge"}
        )

    def test_reported_errors(self):
        for data, summary, k in (
            (
                [r for r in self.a if r["status"] == "audit"],
                obj("results/audit.json"),
                "forecast",
            ),
            (self.f, obj("results/fresh.json")["overall"]["refined"], "refined"),
        ):
            err = [
                abs(int(r["adaptive"]) / int(r["original"]) - float(r[k])) * 100 for r in data
            ]
            self.assertAlmostEqual(summary["mae_pp"], sum(err) / len(err), places=10)
            self.assertEqual(
                summary["worse"], sum(int(r["adaptive"]) > int(r["original"]) for r in data)
            )

    def test_matrix(self):
        try:
            import numpy as np
            from scipy.sparse import load_npz
        except ImportError:
            self.skipTest("Install numpy and scipy for matrix verification")
        for key, name, table, column in (
            ("A", "forest", self.a, "forecast"),
            ("A_refined", "refined", self.f, "refined"),
        ):
            matrix = load_npz(root / "models" / (key + ".npz"))
            model = obj("models/" + name + ".json")
            self.assertEqual(matrix.shape, (len(table), 128))
            self.assertTrue(np.all(matrix.data >= 0))
            self.assertTrue(np.allclose(matrix.sum(axis=1), 1, atol=1e-12, rtol=0))
            predicted = matrix @ model["labels"]
            self.assertTrue(
                np.allclose(predicted, [float(r[column]) for r in table], atol=1e-12, rtol=0)
            )
            self.assertEqual(
                model["columns"], [int(r["id"]) for r in rows("results/queries.csv")]
            )

    def test_web_bundle(self):
        html = (root / "Kernel-Lens.html").read_text()
        raw = base64.b64decode(re.search('id="bundle">([^<]+)', html).group(1))
        self.assertEqual(raw, (root / "catalog/lens.json.gz").read_bytes())
        d = json.loads(gzip.decompress(raw))
        self.assertEqual(d["builds"], self.catalog["builds"])
        self.assertEqual(d["forest"], obj("models/refined.json"))
        self.assertEqual(d["fresh"], obj("results/fresh.json"))
        self.assertNotIn("@@BUNDLE@@", html)

    def test_cli(self):
        def ask(*args):
            return subprocess.run(
                ["node", "ask.js", *args], cwd=root, text=True, capture_output=True
            )

        ans = ask("--binary", "bin/adaptive/bzImage", "--json", "show source for sort_one_run")
        self.assertEqual(ans.returncode, 0, ans.stderr)
        r = json.loads(ans.stdout)
        self.assertEqual(r["sources"][0]["path"], "lib/sort.c")
        self.assertEqual(r["verified"]["id"], "adaptive")
        self.assertNotEqual(
            ask(
                "--binary", "bin/original/sort.o", "--build", "adaptive", "show patch"
            ).returncode,
            0,
        )
        self.assertNotEqual(ask("--binary", "COPYING", "show source").returncode, 0)


if __name__ == "__main__":
    unittest.main()
