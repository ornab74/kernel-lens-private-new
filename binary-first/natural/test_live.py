"""Isolate the two resource roots and exercise a real pipe without waiting for EOF."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

from blocks import native
from check import generated,run
from live.protocol import flatten,observe,transcript
from reader import decode
from shared import ROOT,save

ECHO = """PROGRAM
turn = 0
while true {
   item = line()
   if item == -1 { break }
   turn = turn + 1
   print(turn)
   emit(item)
   nl()
}
END
"""


def invoke(*args,ok=True):
    p = subprocess.run([sys.executable,"-B","-m","live",*args],cwd=ROOT,timeout=60,capture_output=True)
    if (p.returncode==0)!=ok:
        raise AssertionError((p.returncode,p.stderr[-500:]))
    return p


class Live(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.answer = self.root/"answer.json"
        self.visible = self.root/"visible.json"
        self.check = self.root/"reserved.json"
        self.destination = self.root/"program"
        self.answer.write_text(json.dumps(dict(text=ECHO)))
        self.visible.write_text(json.dumps([["x","1x"],["a b","2a b"],["","3"]]))
        self.check.write_text(json.dumps([["123","1123"],["雪","2雪"]]))

    def replay(self,*extra,ok=True):
        return invoke("replay",self.answer,self.destination,"--case",self.visible,"--test",self.check,*extra,ok=ok)

    def test_response(self):
        self.replay(*(("--cc","gcc","--cc","tcc") if os.environ.get("VERIFY_C")=="1" else ()))
        manifest = json.loads((self.destination/"manifest.json").read_bytes())
        self.assertEqual(manifest["withheld"],1)
        self.assertEqual(manifest["visible"],1)
        elf = self.destination/"app"
        self.assertEqual(run(elf,b""),(0,b""))
        self.assertEqual(run(elf,b"one\r\ntwo\nlast"),(0,b"1one\n2two\n3last\n"))
        for fragment in (True,False):
            rows = transcript([(str(i),str(i+1)+str(i)) for i in range(50)])
            status,pairs = observe(elf,rows,fragment=fragment)
            self.assertTrue(status["ok"])
            self.assertEqual(len(pairs[0]),50)
        # Different target images are rejected even though the instruction model is identical.
        with self.assertRaises(ValueError):
            decode(elf.read_bytes())
        for arg,filename in (([],"recovered.c"),(["--structured"],"readable.c")):
            invoke("recover",elf,self.root/filename,*arg)
            self.assertEqual((self.root/filename).read_bytes(),(self.destination/filename).read_bytes())
        self.assertIn(b"line",invoke("read",elf).stdout)

    def test_fragment_and_large(self):
        self.replay()
        p = self.destination/"app"
        s = "z"*65535
        rows = transcript([(s,"1"+s)])
        self.assertTrue(observe(p,rows,fragment=True)[0]["ok"])
        # Cumulative input bound, including a stream with no newline.
        self.assertEqual(run(p,b"A"*(16*1024**2+1)),(3,b""))

    def test_interactive_gate(self):
        plan,base = generated(native(ECHO))
        p = self.root/"batch"
        save(p,base,True)
        x,y = flatten(transcript([["x","1x"]]))
        self.assertEqual(run(p,x),(0,y))
        r,_ = observe(p,transcript([["x","1x"]]),timeout=.35)
        self.assertEqual(r["reason"],"response timeout")
        invoke("read",p,ok=False)

    def test_independent_gate(self):
        self.check.write_text(json.dumps([["z","unexpected"]]))
        self.replay(ok=False)
        self.assertFalse((self.destination/"app").exists())
        self.assertFalse((self.destination/"readable.c").exists())

    def test_malformed(self):
        for raw in ({"x":1},[["a"]],[["a\nb","answer"]],[["a",1]]):
            with self.assertRaises(ValueError):
                transcript(raw)

    def test_disallowed(self):
        self.answer.write_text(json.dumps(dict(text="PROGRAM\nx = line()\ny = size()\nprint(y)\nEND")))
        self.replay(ok=False)
        self.assertFalse((self.destination/"app").exists())

    def test_repair(self):
        self.answer.write_text(json.dumps(dict(text=ECHO.replace("turn = turn + 1","turn += 1"))))
        self.replay()
        selected = json.loads((self.destination/"selection.json").read_bytes())
        self.assertEqual(selected["kind"],"normalized")
        self.assertEqual(selected["raw"]["status"],"FORMAT")

    def test_refusal(self):
        self.answer.write_text(json.dumps(dict(text="CLARIFY")))
        self.replay(ok=False)
        self.assertNotIn("answer",json.loads((self.destination/"selection.json").read_bytes()))

    def test_verify_transfer(self):
        a,b = (json.loads((p/"intervals.json").read_bytes()) for p in (ROOT,ROOT/"live"))
        self.assertNotEqual(a.pop("abi"),b.pop("abi"))
        self.assertEqual(a,b)
        self.assertTrue((ROOT/"live/lib/service.bin").read_bytes()!=(ROOT/"lib/service.bin").read_bytes())
