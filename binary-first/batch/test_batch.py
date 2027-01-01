import json
from pathlib import Path
import subprocess
import tarfile
from tempfile import TemporaryDirectory
import unittest

import validate_batch as v
from validate_batch import HERE, WRITER, MEMBER, compose, lanes, child, review
from compose import fit
import time_batch


class Batch(unittest.TestCase):
    def test_model(self):
        self.assertEqual(v.packager.build(),WRITER.read_bytes())
        self.assertEqual(v.packager.proof(WRITER.read_bytes()),json.loads((HERE/"model.json").read_bytes()))
        self.assertEqual(v.sources(),json.loads(v.RESULT.read_bytes())["sources"])
        # Compose all 2,040 numbered command spellings and seven fixed verbs.
        previous = fit.train()
        model = compose.model()
        count = 0
        for p,ops in v.words.single():
            scalar = fit.image(fit.predict(previous,p))
            self.assertEqual(compose.image(p),lanes.vector(scalar))
            count += 1
        self.assertEqual(count,2047)
        self.assertEqual(len(model),32)

    def test_partial_projection(self):
        for row in [[],[1],[0,1,2,3,4,5,6,9], [10]*8, [7,6,5,4,3,2,1,0]]:
            with self.assertRaises(ValueError):
                compose.collapse(row)
        self.assertEqual(compose.collapse(list(range(8))).render(165),b"\xa5")
        self.assertEqual(compose.collapse([8]*8+[9]*8).render(None),b"\xff\0")

    def test_last_line(self):
        beginning = (v.PROMPT+b"\n")*255
        for final in (b"\n",b"\xff",b"add 0",b"invert\x00",b"half\nhalf",b"word",
                      b"invert then", b"add 1 then half then half then double then half"):
            self.assertEqual(child(WRITER,beginning+final),(2,b""))
        for suffix in (b"invert",b"half".ljust(511),b"add 255\r\n"):
            block = beginning+suffix
            self.assertEqual(child(WRITER,block),(0,compose.archive(block)))

    def test_archive(self):
        prompts = (HERE/"example.txt").read_bytes()
        expected = (HERE/"example.tar").read_bytes()
        self.assertEqual(compose.archive(prompts),expected)
        self.assertEqual(child(WRITER,prompts),(0,expected))
        programs = v.parse(expected,4)
        for j,(program,raw) in enumerate(zip(programs,prompts.splitlines(),strict=True),1):
            ops,wide = review.decode(program)
            self.assertTrue(wide)
            self.assertEqual(review.curve(ops),(HERE/f"expected-{j:03}.u8").read_bytes())
            self.assertEqual(lanes.vector(child(v.WORDS/"proof-words",raw)[1]),program)
        self.assertEqual(programs[0],(HERE.parent/"lanes/example-vector").read_bytes())
        for offset in (0,9,100,127,148,155,156,257,510,512,1024,1500,MEMBER,4*MEMBER,-1):
            changed = bytearray(expected)
            changed[offset] ^= 1
            with self.assertRaises((tarfile.TarError,ValueError)):
                v.parse(bytes(changed),4)

    def test_many_short_reads(self):
        group = [v.PROMPT,b"subtract 255",b"halve",b"invert"]*64
        data = b"\n".join(group)
        with subprocess.Popen([WRITER],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE,bufsize=0) as p:
            for i in range(0,len(data),29):
                p.stdin.write(data[i:i+29])
            raw,err = p.communicate(timeout=10)
            self.assertEqual((p.returncode,err,raw),(0,b"",compose.archive(data)))

    def test_identical_methods(self):
        group = time_batch.expected(list(v.words.single())[:19])
        for name in time_batch.METHODS:
            with TemporaryDirectory() as root:
                result = time_batch.run_one(name,group,Path(root))
            self.assertEqual(result["executions"],19)
            self.assertEqual(result["files"],time_batch.identifiers([group])[0]["files"])


if __name__ == "__main__":
    unittest.main()
