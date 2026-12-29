#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Host-only checks for a third ISA, shared inputs and the private virt machine."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
import armuser
import comparisons
import footprint
import guest_boot
import rv_boot
import rv_inputs
import transfer
from provenance import reference_build,config_name,digest
from surface import read


class RiscvTests(unittest.TestCase):
    def test_shared_inputs(self):
        for path in ["manifest.json","arm-manifest.json","rv-manifest.json","rv-runtime.json"]:
            if not (ROOT/"config"/path).exists():
                self.skipTest("requires all three guest manifests")
        self.assertGreater(rv_inputs.fixture(ROOT)["entries"],346)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"config").mkdir()
            for f in ["manifest.json","arm-manifest.json","rv-manifest.json","rv-runtime.json"]:
                shutil.copyfile(ROOT/"config"/f,root/"config"/f)
            p=root/"config/rv-manifest.json"
            doc=read(p)
            del doc["fixture/payload"]
            p.write_text(json.dumps(doc))
            with self.assertRaisesRegex(ValueError,"cross-architecture"):
                rv_inputs.fixture(root)

    def test_distinct_triples(self):
        all_paths={str(k):[k,k,0,0,0] for k in range(8)}
        total=footprint.union_totals(all_paths,all_paths,1,2,{},4)[0]
        self.assertEqual(total["compiled"],7)
        for key in ("x86_only","arm_only","rv_only","both","arm_rv","x86_rv","all_three"):
            self.assertEqual(total[key],1)
        with self.assertRaisesRegex(ValueError,"unclassified"):
            footprint.union_totals(all_paths,all_paths,1,2,{})

    def test_transfer_identity(self):
        base,change=transfer.destination(riscv=True)
        self.assertEqual((base,change),("rvbase","rvstack"))
        self.assertEqual(transfer.family(change),transfer.RISCV)
        self.assertEqual(reference_build(change),base)
        self.assertEqual(config_name(change),"riscv64.config")
        self.assertEqual(comparisons.REFERENCES[change],base)
        with self.assertRaises(ValueError):
            transfer.destination(armplus=True,riscv=True)
        if (ROOT/"patches/rvstack.patch").is_file():
            self.assertEqual(digest(ROOT/"patches/rvstack.patch"),digest(ROOT/"patches/stack.patch"))

    def test_boot_routing(self):
        with patch.object(rv_boot,"boot",return_value=1) as rv,patch.object(guest_boot,"original",return_value=2) as plain:
            self.assertEqual(guest_boot.boot(Path("rvbase/Image"),None,None,"kunit"),1)
            self.assertEqual(guest_boot.boot(Path("rvstack/Image"),None,None,"kunit"),1)
            self.assertEqual(guest_boot.boot(Path("armbase/Image"),None,None,"kunit"),2)
            self.assertEqual(guest_boot.boot(Path("broadopt/bzImage"),None,None,"kunit"),2)
            with self.assertRaises(ValueError):
                guest_boot.boot(Path("rvbase/Image"),None,None,"measure",suite="postgres")
            self.assertEqual((rv.call_count,plain.call_count),(2,2))

    def test_explicit_jobs_and_control(self):
        self.assertEqual(rv_boot.workload_ids("noop,snmp,netstat"),["noop","netstat","snmp"])
        for x in ("redis","noop,,redis","noop,unknown","noop,redis,redis"):
            with self.assertRaises(ValueError):
                rv_boot.workload_ids(x)
        self.assertEqual(len(rv_boot.workload_ids("all")),36)
        with self.assertRaises(ValueError):
            rv_boot.boot(None,None,None,"measure",cpus=2)
        with self.assertRaises(ValueError):
            rv_boot.boot(None,None,None,"audit",cpus=1)

    def test_port_specific_loader(self):
        try:
            armuser.configure("riscv64")
            self.assertEqual(armuser.ident,243)
            self.assertEqual(armuser.loader,"ld-linux-riscv64-lp64d.so.1")
            with self.assertRaises(KeyError):
                armuser.configure("unexpected")
        finally:
            armuser.configure("aarch64")
        self.assertEqual(armuser.ident,183)

if __name__=="__main__":
    unittest.main()
