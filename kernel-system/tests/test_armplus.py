#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Check the prospective Arm64 transfer family and configuration."""
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
import arm_inputs
import comparisons
import transfer
from provenance import reference_build,config_name,digest
from surface import read,tag


class ArmPlus(unittest.TestCase):
    def test_family(self):
        a,b=transfer.destination(False,True)
        self.assertEqual((a,b),("armplus","armplusstack"))
        self.assertEqual(transfer.family(a),transfer.family(b))
        self.assertEqual(reference_build(b),a)
        self.assertEqual(comparisons.REFERENCES[b],a)
        self.assertEqual(config_name(b),config_name(a))
        self.assertNotEqual(config_name(b),config_name("armstack"))
        self.assertEqual(transfer.destination(True),transfer.BROAD)
        self.assertEqual(transfer.destination(),transfer.ARM)
        with self.assertRaises(ValueError):
            transfer.destination(True,True)

    def test_configuration(self):
        doc=arm_inputs.configuration(ROOT)
        self.assertGreater(len(doc["outside_wide"]),0)
        self.assertTrue(set(doc["outside_wide"]).issubset(doc["extras"]))
        self.assertTrue(set(doc["outside_wide"]).isdisjoint(doc["removed"]))
        self.assertEqual(digest(ROOT/"config/armplus.config"),doc["resolved"])
        self.assertEqual(doc["tool"],digest(ROOT/"tools/arm_extend.py"))

    def test_different_choices(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for path in [*arm_inputs.CONFIGS,"tools/arm_extend.py"]:
                (root/path).parent.mkdir(exist_ok=True,parents=True)
                shutil.copyfile(ROOT/path,root/path)
            data=read(root/"config/armplus.json")
            data["choices"]="1"*64
            (root/"config/armplus.json").write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError,"resolved"):
                arm_inputs.configuration(root)

    def test_same_source_patch(self):
        if not (ROOT/"patches/stack.patch").exists():
            self.skipTest("requires the selected x86 patch")
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            (p/"patches").mkdir()
            (p/"config").mkdir()
            shutil.copyfile(ROOT/"patches/stack.patch",p/"patches/stack.patch")
            shutil.copyfile(ROOT/"config/actions.json",p/"config/actions.json")
            for _ in range(2):
                transfer.configure(p,armplus=True)
            self.assertEqual(digest(p/"patches/stack.patch"),digest(p/"patches/armplusstack.patch"))
            rows=read(p/"config/actions.json")
            self.assertEqual(rows["stack"]["files"],rows["armplusstack"]["files"])
            (p/"patches/armplusstack.patch").write_text("mismatch")
            with self.assertRaisesRegex(ValueError,"different source"):
                transfer.configure(p,armplus=True)

    def test_arm_module_binding(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            (root/"analysis/linked").mkdir(parents=True)
            parts={"sound/example.ko":[("sound/example.o","sound/example.c")]}
            meta=dict(arch="arm64",config="fixed",image="A",index_hash="B",modules={"sound/example.ko":{}})
            table=dict(sources={"sound/example.c":"hash"})
            with patch.object(arm_inputs,"configuration",return_value=dict(resolved="fixed")), \
                 patch.object(arm_inputs.components,"verify",return_value=({"lists":"C"},parts)):
                doc,links=arm_inputs.proof(root,"armplus",meta,table,objects=root)
                self.assertEqual(doc["parts"],1)
                self.assertEqual(doc["resolved"],tag(links))
                self.assertEqual(arm_inputs.proof(root,"armplus",meta,table),(doc,links))
                with self.assertRaisesRegex(ValueError,"different Arm64 module"):
                    arm_inputs.proof(root,"armplus",dict(meta,image="D"),table)
                with self.assertRaisesRegex(ValueError,"wrong build"):
                    arm_inputs.proof(root,"armplus",dict(meta,arch="x86_64"),table)
                with self.assertRaisesRegex(ValueError,"unknown primary"):
                    arm_inputs.proof(root,"armplus",meta,dict(sources={}))

if __name__=="__main__":
    unittest.main()
