"""Make sure recovery cannot silently promote a rejected measurement."""

from base64 import b64decode
from contextlib import ExitStack, redirect_stdout
from hashlib import sha256
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from hyperscale import release
from hyperscale.unseen import retain
from hyperscale.unseen.design import schedule
from hyperscale.unseen.records import digest, pack, path_for, put, read, write_or_verify


class AttemptTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.row = schedule("6.12.123", "applications")[15]

    def fake(self, path, serial=b"rejected serial"):
        (path/"serial.txt").write_bytes(serial)
        (path/"counters.csv").write_bytes(b"1,23,45\n")

    def reject(self, path):
        name = path_for(self.root, self.row).name+"."+digest(path/"serial.txt")[:16]
        dest = self.root/"failures"/self.row["release"]/self.row["panel"]/name
        put(dest, pack(self.row, path, ("serial.txt",)))
        return dest

    def test_preserve_only_failed_counters_after_guest_cleanup(self):
        opened = {}
        with ExitStack() as stack:
            with TemporaryDirectory(dir=self.root, prefix="field-") as a, \
                    TemporaryDirectory(dir=self.root, prefix="field-") as b:
                self.fake(Path(a), b"accepted serial")
                self.fake(Path(b))
                failure = self.reject(Path(b))
                for _ in range(2):
                    retain.watch(self.root, opened, stack)
                self.assertEqual(len(opened), 2)
            self.assertFalse(Path(a).exists() or Path(b).exists())
            with redirect_stdout(StringIO()):
                retain.preserve(self.root, {failure}, opened.values(), ["ValueError: interval"])
            self.assertEqual(opened[Path(a)/"counters.csv"][1].tell(), 0)
        receipt = release.attempts(self.root, [self.row])
        self.assertEqual((receipt["rejected"], receipt["counter_streams_retained"]), (1, 1))
        key = sha256(b"rejected serial").hexdigest()
        path = self.root/"diagnostics"/(key+".json")
        doc = read(path)
        self.assertEqual(b64decode(doc["counters_csv"]), b"1,23,45\n")
        self.assertEqual(doc["assignment"], self.row)
        self.assertFalse(path_for(self.root, self.row).exists())
        path.write_bytes(path.read_bytes().replace(doc["counter_sha256"].encode(), b"0"*64))
        with self.assertRaisesRegex(ValueError, "diagnostic mismatch"):
            release.attempts(self.root, [self.row])

    def test_replay_rejects_changed_rejection_or_unregistered_slot(self):
        self.fake(self.root)
        path = self.reject(self.root)
        self.assertEqual(release.attempts(self.root, [self.row])["counter_streams_retained"], 0)
        with self.assertRaisesRegex(ValueError, "unregistered failed"):
            release.attempts(self.root, [])
        self.fake(self.root, b"another serial")
        path.write_bytes(pack(self.row, self.root, ("serial.txt",)))
        with self.assertRaisesRegex(ValueError, "changed failed serial"):
            release.attempts(self.root, [self.row])

    def test_pre_retry_record_cannot_be_replaced(self):
        paths = [path_for(self.root, row) for row in schedule("6.12.123", "applications")[:20]
                 if row != self.row]
        for path in paths:
            put(path, path.name.encode())
        write_or_verify(self.root/"pre-retry-6.12.123-applications.json",
                        {str(path.relative_to(self.root)): digest(path) for path in paths})
        self.assertEqual(release.recovery(self.root), 19)
        paths[0].write_bytes(b"different measurement")
        with self.assertRaisesRegex(ValueError, "pre-retry record"):
            release.recovery(self.root)
