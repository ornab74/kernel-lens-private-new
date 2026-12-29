#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Small negative controls for the wider x86-64 build and transfer."""
from copy import deepcopy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from broad_coverage import check_settings, description
from deps import settings
from surface import digest, read, tag
from transfer import family, BROAD, ARM, OPTIMIZED
import wideopt as w


class GeneratedHeaders(unittest.TestCase):
    def test_only_one_verified_debug_path_can_be_added(self):
        from unittest.mock import patch
        initial=dict(delta={"fs/a.c":"hash"})
        later=dict(delta={"fs/a.c":"hash",w.HEADER:w.HEADER_SHA})
        self.assertEqual(w.source_change(ROOT,initial,initial),{})
        with patch.object(w,"digest",return_value=w.HEADER_SHA):
            self.assertEqual(w.source_change(ROOT,initial,later),{w.HEADER:w.HEADER_SHA})
            for bad in [dict(delta={**later["delta"],"fs/a.c":"other"}),
                        dict(delta={**later["delta"],"@build/another.h":"unseen"}),
                        dict(delta={"fs/a.c":"hash",w.HEADER:"unverified"})]:
                with self.assertRaises(ValueError):
                    w.source_change(ROOT,initial,bad)
            with self.assertRaises(ValueError):
                w.source_change(ROOT,later,initial)
        with patch.object(w,"digest",return_value="different"):
            with self.assertRaises(ValueError):
                w.source_change(ROOT,initial,later)


class WiderBuild(unittest.TestCase):
    def setUp(self):
        self.table={"fs/a.o":"fs/a.c","fs/b.o":"fs/b.c","mm/c.o":"mm/c.c","mm/d.o":"mm/d.c"}
        self.policy=dict(units={k:dict(source=v) for k,v in self.table.items()},
                         policy=dict(flags=["--param=inline-unit-growth=35"]))
        self.inputs=dict(files={str(Path(k).with_suffix(".gcda")):{} for k in self.table},active=4)
        self.edited=["fs/b.c"]
        self.spec=w.select(self.inputs,self.table,self.table,self.edited,self.policy)

    def test_configuration_control(self):
        from diagnostics import configuration,boot_fixture
        from broad_coverage import PILOT,MAIN
        for k in ("config","source","inputs","notes","prefix","key","objects"):
            self.assertNotEqual(getattr(PILOT,k),getattr(MAIN,k))
        self.assertEqual(len(configuration(ROOT)),5)
        self.assertIn("CONFIG_GCOV_KERNEL",check_settings(
            settings(ROOT/PILOT.source),settings(ROOT/PILOT.config)))
        if (ROOT/"rejected/broad-startup-01/no-device.txt").exists():
            self.assertEqual(boot_fixture(ROOT)["failed"],1)

    def test_different_coverage_scope(self):
        a,b=[settings(ROOT/"config"/name) for name in ("broad.config","broadcov.config")]
        self.assertIn("CONFIG_GCOV_KERNEL",check_settings(a,b))
        with self.assertRaises(ValueError):
            check_settings(a,dict(b,CONFIG_NET="n"))
        with self.assertRaises(ValueError):
            check_settings(a,dict(b,CONFIG_GCOV_PROFILE_ALL="n"))
        self.assertEqual([],description()["files"])

    def test_unique_pairs(self):
        for k in [BROAD,ARM,OPTIMIZED]:
            self.assertEqual(family(k[1]),k)
        self.assertEqual(family("broadbase"),BROAD)
        with self.assertRaises(ValueError):
            family("tuned")

    def test_panels(self):
        from entryapps import protocol,PLAIN,WIDE
        a,b=protocol(PLAIN),protocol(WIDE)
        self.assertEqual(a["panels"],b["panels"])
        self.assertEqual([b["reference"],b["candidate"]],list(OPTIMIZED))
        self.assertNotEqual(WIDE.models,PLAIN.models)
        self.assertNotEqual(WIDE.results,PLAIN.results)

    def test_only_unchanged_c_input(self):
        target=dict(self.table)
        del target["mm/c.o"]
        target["mm/d.o"]="other/name.c"
        m=w.select(self.inputs,self.table,target,self.edited,self.policy)
        self.assertEqual(m["targets"],{"fs/a.o":"fs/a.c"})
        self.assertEqual(m["inline"],["fs/a.o"])
        self.assertEqual(m["masked"],["fs/b.o","mm/c.o","mm/d.o"])
        self.assertEqual(m["skipped"]["fs/b.o"],"edited source")
        self.assertEqual(m["skipped"]["mm/d.o"],"different build input")

    def test_disallow_noncanonical_or_make_special_names(self):
        for p in ["x/../file.gcda","x//a.gcda","x/./a.gcda","a b.gcda","/t.gcda",
                  "fs/z%.gcda","fs/t$(o).gcda","fs/a.gcno"]:
            invalid=deepcopy(self.inputs)
            invalid["files"][p]={}
            invalid["active"]+=1
            with self.subTest(p=p),self.assertRaises(ValueError):
                w.select(invalid,self.table,self.table,self.edited,self.policy)

    def test_policy_source_changed(self):
        self.policy["units"]["fs/a.o"]["source"]="oops"
        with self.assertRaises(ValueError):
            w.select(self.inputs,self.table,self.table,self.edited,self.policy)

    def test_confirm_both_backend_passes(self):
        records=[dict(object=n,status="applied",flags=w.FLAGS) for n in self.spec["targets"]]
        accepted={n:dict(object=n,status="applied",options=self.policy["policy"]["flags"])
                  for n in self.spec["inline"]}
        def confirm():
            return w.inline_evidence(self.spec,self.policy,records,accepted)
        self.assertEqual(confirm()["accepted"],3)
        del accepted["mm/d.o"]
        with self.assertRaises(ValueError):
            confirm()
        fallback=next(r for r in records if r["object"]=="mm/d.o")
        fallback.update(status="fallback",reason="fixture")
        proof=confirm()
        self.assertEqual(proof["accepted"],2)
        self.assertEqual(proof["units"][-1]["diagnostic"],"fixture")
        accepted["mm/d.o"]=dict(proof["units"][-1])
        self.assertEqual(proof,confirm())
        accepted["fs/b.o"]=dict(object="fs/b.o")
        with self.assertRaises(ValueError):
            confirm()
        del accepted["fs/b.o"]
        fallback["flags"]=w.FLAGS[:-1]
        with self.assertRaises(ValueError):
            confirm()

    def test_scope_is_checked_in_kbuild_commands(self):
        with TemporaryDirectory() as d:
            obj=Path(d)
            for name in self.table:
                path=(obj/name).with_name("."+Path(name).name+".cmd")
                path.parent.mkdir(exist_ok=True)
                compiler=str(ROOT/"tools/feedback-cc") if name in self.spec["targets"] else "gcc"
                path.write_text("savedcmd_"+name+" := "+compiler+" -c a.c\n")
            self.assertEqual(set(w.commands(obj,self.table,self.spec["targets"])),set(self.spec["targets"]))
            with self.assertRaises(ValueError):
                w.commands(obj,self.table,self.table)

    def test_restore_after_interruption(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            for name,info in self.inputs["files"].items():
                p=root/"profiles"/name
                p.parent.mkdir(parents=True,exist_ok=True)
                p.write_bytes(name.encode())
                (root/"obj"/name).parent.mkdir(parents=True,exist_ok=True)
                info["feedback"]=digest(p)
            with self.assertRaises(InterruptedError):
                with w.placed(root/"obj",self.spec,self.inputs,root/"profiles"):
                    self.assertEqual(len(list((root/"obj").rglob("*.gcda"))),3)
                    self.assertFalse((root/"obj/fs/b.gcda").exists())
                    raise InterruptedError
            self.assertFalse(list((root/"obj").rglob("*.gcda")))
            old=root/"obj/mm/c.gcda"
            old.write_bytes(b"do not replace")
            with self.assertRaises(ValueError):
                with w.placed(root/"obj",self.spec,self.inputs,root/"profiles"):
                    self.fail()
            self.assertEqual(list((root/"obj").rglob("*.gcda")),[old])
            self.assertEqual(old.read_bytes(),b"do not replace")


if __name__=="__main__":
    unittest.main()
