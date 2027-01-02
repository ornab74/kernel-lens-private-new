"""Run the public image-only workflow without access to sibling files."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase,skipUnless

from shared import ROOT,sha


class RoundTrips(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)

    def invoke(self,contents,*args,good=True):
        raw = self.home/"unlabelled"
        raw.write_bytes(contents)
        raw.chmod(0o600)
        output = self.home/"inspect"
        p = subprocess.run([sys.executable,"-B",ROOT/"roundtrip.py",raw,output,*args],
                           cwd=self.home,capture_output=True,timeout=40)
        if good:
            self.assertEqual(p.returncode,0,p.stderr[:200])
            result = json.loads((output/"roundtrip.json").read_bytes())
            self.assertEqual(result["image"]["sha256"],sha(contents))
            for name,digest in result["files"].items():
                self.assertEqual(sha((output/name).read_bytes()),digest)
                self.assertFalse(os.access(output/name,os.X_OK))
            return output,result
        self.assertNotEqual(p.returncode,0)
        self.assertNotIn(b"Traceback",p.stderr)
        self.assertFalse(output.exists())
        return p.stderr

    def test_interactive_decode(self):
        original = ROOT/"live/examples/draft"
        path,result = self.invoke((original/"app").read_bytes())
        self.assertFalse(result["ran"])
        self.assertEqual(result["target"],"interactive")
        self.assertEqual((path/"plan.liv").read_bytes(),(ROOT/"live/plans/assistant/draft.liv").read_bytes())
        for title in ("readable.c","recovered.c"):
            self.assertEqual((path/title).read_bytes(),(original/title).read_bytes())

    def test_batch(self):
        folder = ROOT/"examples/runs"
        path,result = self.invoke((folder/"app").read_bytes(),"--case",folder/"input",folder/"expected","--rounds","3")
        self.assertEqual(result["target"],"batch")
        self.assertTrue(result["ran"])
        self.assertEqual((path/"plan.act").read_bytes(),(ROOT/"portable/plans/assistant/runs.act").read_bytes())
        self.assertEqual(len(result["checks"][0]["observations"]),3)
        self.assertTrue(all(p["ns"]["native"]["process"]>0 for p in result["checks"][0]["observations"]))

    @skipUnless(os.getenv("VERIFY_C"),"requires GCC and TinyCC")
    def test_interactive_execution(self):
        folder = ROOT/"live/examples/tickets"
        _,result = self.invoke((folder/"app").read_bytes(),"--session",folder/"session.json","--cc","gcc",
                               "--cc","tcc","--rounds","2")
        self.assertEqual(len(result["execution"]["rebuilds"]),4)
        sessions = result["checks"][0]
        self.assertEqual(len(sessions["observations"]),2)
        self.assertEqual(len(sessions["median_ns"]),5)
        for times in sessions["median_ns"].values():
            self.assertGreater(times["subsequent_median"],0)
            self.assertGreater(times["process"],times["first"])

    def test_wrong_session(self):
        bad = self.home/"wrong.json"
        bad.write_text('[["FLIP 1 1","0"]]')
        self.invoke((ROOT/"live/examples/canvas/app").read_bytes(),"--session",bad,good=False)

    def test_wrong_batch(self):
        folder = ROOT/"examples/runs"
        self.invoke((folder/"app").read_bytes(),"--case",folder/"input",folder/"input",good=False)

    def test_changed_data(self):
        raw = bytearray((ROOT/"examples/requests/app").read_bytes())
        raw[350] = 1
        self.invoke(raw,good=False)
        raw[350] = 0
        self.invoke(raw[:-1],good=False)
        self.invoke(b"other file",good=False)

    def test_wrong_abi_or_bounds(self):
        raw = (ROOT/"examples/queue/app").read_bytes()
        self.invoke(raw,"--session",ROOT/"live/examples/bins/session.json",good=False)
        for n in (0,101):
            self.invoke(raw,"--rounds",str(n),good=False)
        self.invoke(raw,"--cc","gcc",good=False)
