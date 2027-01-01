"""Exercise the public restore path with small local artifacts."""

from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import restore
from hyperscale.unseen import archive, runtime


class ArtifactTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.manifest = self.root / "manifest.json"
        self.manifest.write_text('{"schema":1,"files":{}}')
        (self.root / "README.md").write_text("# Artifacts\n")
        self.data = b"example artifact"
        self.src = self.root / "blob"
        self.src.write_bytes(self.data)
        self.output = "downloads/linux-field/example.bsdiff"
        self.entry = (self.output, self.src, sha256(self.data).hexdigest(), "field-test")

    def test_storage_is_idempotent_and_verified(self):
        with patch.object(archive.subprocess, "check_output", return_value="artifacts\n"), \
                patch.object(restore, "MAX", 6), patch("builtins.print"):
            archive.stage(self.root, [self.entry])
            content = self.manifest.read_bytes()
            archive.stage(self.root, [self.entry])
            self.assertEqual(content, self.manifest.read_bytes())
            entry = restore.verify_manifest(content, self.root)[self.output]
            self.assertEqual(len(entry["parts"]), 3)
            out = self.root / self.output
            restore.unpack(entry, out, lambda part: (self.root / part).read_bytes())
            self.assertEqual(out.read_bytes(), self.data)
            (self.root / entry["parts"][0]["path"]).write_bytes(b"broken")
            with self.assertRaisesRegex(ValueError, "existing part"):
                archive.stage(self.root, [self.entry])

    def test_wrong_branch_or_digest_rejected(self):
        with patch.object(archive.subprocess, "check_output", return_value="main\n"):
            with self.assertRaisesRegex(ValueError, "branch"):
                archive.stage(self.root, [self.entry])
        self.src.write_bytes(b"other")
        with self.assertRaisesRegex(ValueError, "unverified"):
            archive.parts(self.root, *self.entry[1:])
        self.assertFalse((self.root / "parts").exists())

    def test_normalize_only_verified_build_paths(self):
        src, obj = self.root/"src", self.root/"obj"
        expected = f"tool {runtime.FIXTURE_SOURCE}/a {runtime.FIXTURE_OBJECTS}/b"
        command = f"tool {src}/a {obj}/b"
        record = self.root/".test.cmd"
        record.write_text(command)
        hashes = {"linux/.test.cmd": ["0o100644", len(expected), sha256(expected.encode()).hexdigest()]}
        self.assertEqual(runtime.normalize_commands(self.root, src, obj, hashes), ["linux/.test.cmd"])
        self.assertEqual(record.read_text(), expected)
        self.assertEqual(runtime.normalize_commands(self.root, src, obj, hashes), [])
        other = command.replace("tool", "other")
        record.write_text(other)
        with self.assertRaisesRegex(ValueError, "content differs"):
            runtime.normalize_commands(self.root, src, obj, hashes)
        self.assertEqual(record.read_text(), other)


if __name__ == "__main__":
    unittest.main()
