#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Smoke tests for the independent layout and GCC main-file name adapter."""
import contextlib
import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from fresh import init
from provenance import RELEASE


class Layout(unittest.TestCase):
    def test_image_only_recipes_do_not_try_cross_architecture_data(self):
        from reproduce import require_x86,build
        from unittest.mock import patch
        require_x86({})
        require_x86({"arch":"x86_64","boot_file":"bzImage"})
        for wrong in ({"arch":"riscv64"},{"arch":"arm64"},{"boot_file":"Image"}):
            with self.assertRaisesRegex(ValueError,"x86-64"):
                require_x86(wrong)
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)/"unused"
            fake={"meta":{"arch":"riscv64","boot_file":"Image"},"ledger":"entry"}
            with patch("reproduce.verified_kit",return_value=fake),self.assertRaisesRegex(ValueError,"x86-64"):
                build("rvbase",dest,Path(tmp)/"unused.gz",1,standalone=True)
            self.assertFalse(dest.exists())


    def test_fresh_copy_contains_independent_patches_only(self):
        archive=ROOT/(RELEASE+".tar.gz")
        if not archive.is_file():
            self.skipTest("release file is elsewhere")
        with tempfile.TemporaryDirectory() as t:
            work=Path(t)/"lab-copy"
            with contextlib.redirect_stdout(io.StringIO()):
                init(work,archive)
            dest=work/"lab"
            names={p.name for p in (dest/"patches").glob("*.patch")}
            self.assertTrue({"mib.patch","digits.patch","smaps.patch","zpages.patch"}<=names)
            self.assertFalse(names&{"joint.patch","broadopt.patch","stack.patch"})
            self.assertEqual((dest/"patches/zpages.patch").read_bytes(),(ROOT/"patches/zpages.patch").read_bytes())
            self.assertTrue((dest/"review"/(RELEASE+"-joint.patch")).is_file())
            self.assertFalse((dest/"models/ledger.jsonl").exists())
            self.assertFalse(any((dest/"results").iterdir()))
            self.assertEqual((work/archive.name).resolve(),archive.resolve())

    @unittest.skipUnless(shutil.which("gcc"),"needs GCC")
    def test_kbuild_logical_parent_spelling(self):
        with tempfile.TemporaryDirectory() as t:
            b=Path(t).resolve()
            osrc=b/"recorded"
            nsrc=b/"relocated"
            rel=Path("drivers/gpu/drm/../../accel/unit.c")
            for source in (osrc,nsrc):
                (source/"drivers/gpu/drm").mkdir(parents=True)
                (source/"drivers/accel").mkdir()
                (source/"drivers/accel/simple.h").write_text("#define V 17\n")
                (source/rel).write_text('#include "simple.h"\nconst char filename[]=__FILE__;\nint value(void){return V;}\n')
            flags=["-O2","-g1","-fmacro-prefix-map="+str(osrc)+"/=","-c"]
            subprocess.run(["gcc",*flags,osrc/rel,"-o","recorded.o"],cwd=b,check=True)
            context=dict(os.environ,LENS_CURRENT_SOURCE=str(nsrc),LENS_RECORDED_SOURCE=str(osrc),
                         LENS_ANNOTATED=str(b/"annotations"),LENS_PRIMARY_ONLY="1")
            subprocess.run([ROOT/"tools/replay-cc",*flags,
                            "-fdebug-prefix-map="+str(nsrc)+"="+str(osrc),
                            "-Wp,-MMD,unit.d",nsrc/rel,"-o","relocated.o"],env=context,cwd=b,check=True)
            self.assertEqual((b/"recorded.o").read_bytes(),(b/"relocated.o").read_bytes())
            deps=(b/"unit.d").read_text()
            self.assertIn(str(nsrc/rel),deps)
            self.assertNotIn(str(b/"annotations"),deps)
            self.assertFalse(any((b/"annotations").iterdir()))


if __name__=="__main__":
    unittest.main()
