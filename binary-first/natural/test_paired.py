"""Exercise the 4B comparison without downloading a language model or sampling new answers."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from local import payload
from paired import collect,compare,measure,score,serve
from shared import ROOT,check,encode,filehash


def stub(text,socket,**options):
    # Synthetic test data in a temporary directory. No connection to a model.
    return dict(**payload(text,**options)[0],engine=serve.ALIAS,fingerprint=collect.FINGERPRINT,
                elapsed_ns=1,text="CLARIFY",finish="stop",usage=dict(total_tokens=2,completion_tokens=1,prompt_tokens=1))


class Pairs(TestCase):
    def test_registration(self):
        spec = collect.manifest()
        self.assertEqual(len(spec["requests"]),42)
        self.assertEqual(list(spec["requests"]),spec["order"])
        for k,panel,group,target,text,identity in collect.requests():
            a,b = (json.loads(payload(text,reasoning=v,**collect.settings(panel))[1]) for v in (True,False))
            self.assertNotEqual(a.pop("chat_template_kwargs"),b.pop("chat_template_kwargs"))
            self.assertEqual(a,b)
            self.assertEqual([m["role"] for m in a["messages"]],["system","user"])
            self.assertEqual(a["messages"][1]["content"],text)
            self.assertEqual(identity,spec["requests"][k]["payload_9b"])
        self.assertEqual(spec["workers"],int(spec["server"][spec["server"].index("--parallel")+1]))

    def test_incompatible_model(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p/"q4.gguf").write_bytes(b"incorrect")
            with self.assertRaisesRegex(ValueError,"digest"):
                serve.validate(p)
            p.chmod(0o755)
            with self.assertRaisesRegex(ValueError,"private"):
                serve.validate(p)

    def test_metadata(self):
        model = stub("one line",None,reasoning=False)
        collect.validate(model,"study","one line")
        for diff in ({"engine":"local"},{"payload":"?"},{"elapsed_ns":0},{"guide":"?"}):
            with self.assertRaises(ValueError):
                collect.validate(dict(model,**diff),"study","one line")
        with self.assertRaises(ValueError):
            collect.validate(model,"study","one line",False)

    def test_archive_resume_and_integrity(self):
        with TemporaryDirectory() as tmp, patch.object(collect,"sample",side_effect=stub) as client, \
                redirect_stdout(StringIO()):
            p = Path(tmp)
            k,panel,_,_,request,_ = next(collect.requests())
            original = p/(k+".json")
            original.write_bytes(encode(dict(name=k,start_ns=0,end_ns=10,invocation=1,schedule=collect.freeze(),
                                             model=stub(request,None,reasoning=False))))
            digest = filehash(original)
            collect.collect(p,None)
            self.assertEqual((client.call_count,len(collect.load(p))),(41,42))
            self.assertEqual(digest,filehash(original))
            self.assertEqual(collect.read(p/"collection.json")["invocations"],2)
            with self.assertRaisesRegex(ValueError,"completed"):
                collect.collect(p,None)
            original.write_bytes(original.read_bytes()+b"\n")
            with self.assertRaisesRegex(ValueError,"membership"):
                collect.load(p)

    def test_exact_decisions(self):
        with patch("session.run",side_effect=AssertionError("negative response executed")):
            for text in ("UNSUPPORTED","CLARIFY","CLARIFY or guess","PROGRAM\nnl()\nEND"):
                r,obs,raw = score.first(dict(text=text),"study","negative","CLARIFY")
                self.assertEqual(r["solved"],text=="CLARIFY")
                self.assertEqual((obs,raw),({},None))

    def test_outcomes(self):
        good,bad = (dict(solved=b,visible="MATCH") for b in (True,False))
        self.assertEqual(compare.outcome(bad),"held-out failure")
        self.assertEqual(compare.paired([(0,1,good,bad),(0,1,bad,good),(0,1,good,good),
                                          (0,1,bad,bad),(0,1,good,bad)]),(1,2,1,1))

    def test_assistant_fixture(self):
        folder = ROOT/"extra/examples/transact"
        model = dict(stub("example",None),text=collect.read(folder/"reply.json")["text"])
        state,observations,raw = score.first(model,"extra","supplement","transact")
        self.assertTrue(state["solved"])
        self.assertEqual(state["assigned"],len(observations))
        self.assertEqual(raw,(folder/"app").read_bytes())

    def test_interactive_fixture(self):
        code = """
from paired.score import activate,first
from shared import check
from paired.collect import BASE,read
activate('live')
folder = BASE/'live/examples/draft'
state,obs,raw = first(read(folder/'reply.json'),'live','interactive','draft')
check(state['solved'] and len(obs)==22 and raw==(folder/'app').read_bytes(),'live checker')
"""
        subprocess.run([sys.executable,"-B","-c",code],check=True,timeout=90,cwd=ROOT)

    def test_zero_eligible(self):
        data = dict(host={"affinity":[1],"tmp":"tmpfs"},wall_ns=10,observations=[[] for _ in range(24)])
        self.assertEqual(measure.aggregate("live",{},data)["measured_executions"],0)
        data["observations"][-1].append({})
        with self.assertRaises(ValueError):
            measure.aggregate("batch",{},data)
