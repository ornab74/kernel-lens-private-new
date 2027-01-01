"""Unit checks of the immutable arithmetic grammar and its message layout."""

import os
from pathlib import Path
import subprocess
import tarfile
import unittest

import checker
from checker import CHECK, HERE, LEVELS
from reference import accepts, review


BATCH = HERE.parent/"batch"
SAMPLE = b"".join((BATCH/f"expected-{i:03}.u8").read_bytes() for i in range(1,5))
SAMPLE += (BATCH/"example.tar").read_bytes()


def form(ops):
    elf = review.construct(ops,True)
    item = tarfile.TarInfo("filter-001")
    item.size, item.mode = len(elf),0o700
    return review.curve(ops)+item.tobuf(format=tarfile.USTAR_FORMAT)+elf.ljust(2048,b"\0")


class CheckTests(unittest.TestCase):
    def compare(self, message, expected):
        self.assertIs(accepts(message), expected)
        result = subprocess.run([CHECK], input=message,capture_output=True,timeout=5)
        self.assertEqual((result.returncode,result.stdout,result.stderr),(0 if expected else 2,b"",b""))

    def test_artifact(self):
        self.assertEqual(CHECK.read_bytes(),checker.build())
        self.compare(SAMPLE,True)
        self.assertEqual(len(tuple(checker.rules())),513)

    def test_specification(self):
        self.compare(SAMPLE[256:512]+SAMPLE[:256]+SAMPLE[512:],False)
        self.compare(SAMPLE[:-1]+b"\x01",False)
        for x in (0,1,15,16,255,256,1023):
            self.compare(SAMPLE[:x]+bytes([SAMPLE[x]^1])+SAMPLE[x+1:],False)

    def test_same_curve_different_program(self):
        a = form((("invert",None),)*2)
        b = form((("invert",None),)*4)
        self.assertNotEqual(a,b)
        self.assertEqual(a[:256],LEVELS)
        self.assertEqual(a[:256],b[:256])
        self.compare(a,True)
        self.compare(b,True)

    def test_bounds(self):
        for arg in (1,85,102,120,128,195,255):
            for name in ("add","sub"):
                self.compare(form(((name,arg),)*4),True)
        for name in ("double","halve","invert"):
            self.compare(form(((name,None),)*4),True)
        for message in (b"",bytes(1024),SAMPLE[:256],SAMPLE[256:],SAMPLE+b"0",
                        bytes(checker.MAX+1),SAMPLE[:-1]):
            self.compare(message,False)

    def test_outside_vocabulary(self):
        for ops in ((), (("add",0),),(("sub",0),),(("and",255),),(("or",85),)):
            self.compare(form(ops),False)

    def test_each_region(self):
        for k in range(4):
            for offset in (0,9,105,131,148,511,512,608,616,768,1026,1279,1284,1535):
                pos = 1024+k*1536+offset
                self.compare(SAMPLE[:pos]+bytes([SAMPLE[pos]^1])+SAMPLE[pos+1:],False)

    def test_short_reads(self):
        with subprocess.Popen([CHECK],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE,bufsize=0) as run:
            for i in range(0,len(SAMPLE),17):
                run.stdin.write(SAMPLE[i:i+17])
            self.assertEqual(run.communicate(timeout=5),(b"",b""))
            self.assertEqual(run.returncode,0)

    def test_bad_input_source(self):
        fd = os.open(Path.cwd(),os.O_RDONLY|os.O_DIRECTORY)
        try:
            process = subprocess.run([CHECK],stdin=fd,capture_output=True,timeout=5)
            self.assertEqual((process.returncode,process.stdout,process.stderr),(1,b"",b""))
        finally:
            os.close(fd)


if __name__ == "__main__":
    unittest.main()
