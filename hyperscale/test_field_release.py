"""Cross-check guest manifests, inventory and publication evidence."""

import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path

from hyperscale import release


class ReceiptTests(unittest.TestCase):
    def test_all_guest_manifests(self):
        self.assertEqual(release.runtime_receipts(), {"audit": 2721, "standard": 2719,
                         "applications": 10197, "exporter": 2721, "postgres": 3022})

    def test_anchor_format(self):
        valid = dict(commit="a"*40, manifest_sha256="0"*64)
        release.check_anchor(valid)
        for invalid in ({"commit": "a"*40}, {**valid, "commit": "main"},
                        {**valid, "manifest_sha256": "x"*64}, {**valid, "unbound": 2}):
            with self.assertRaisesRegex(ValueError, "anchor"):
                release.check_anchor(invalid)

    def test_inventory_covers_extra_raw_files_but_ignores_local_caches(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)/"hyperscale"
            folder = root/"forward/evidence"
            folder.mkdir(parents=True)
            for path in (root/"release.py", root/"field_response.py", root.parent/"restore.py"):
                path.write_text("fixture")
            with patch.object(release, "ROOT", root):
                before = release.inventory()
                (folder/"__pycache__").mkdir()
                (folder/"__pycache__/fixture.pyc").write_text("ignored")
                self.assertEqual(before, release.inventory())
                (folder/"result").write_text("x")
                after = release.inventory()
                self.assertNotEqual(before, after)
                (folder/"result").write_text("y")
                self.assertNotEqual(after, release.inventory())
                (folder/"alias").symlink_to(folder/"result")
                with self.assertRaisesRegex(ValueError, "ambiguous"):
                    release.inventory()
