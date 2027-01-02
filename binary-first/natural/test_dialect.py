"""Independent arithmetic, nesting, continue and signed boundary checks for the optional dialect."""
from random import Random
from unittest import TestCase

from blocks import proposal
from dialect.translate import normalize
from machine import evaluate
from session import screen


def translate(code):
    return normalize("PROGRAM\n"+code+"\nEND")[0]


class CountedLoops(TestCase):
    def test_property(self):
        rng = Random(67182)
        for _ in range(256):
            a,b = rng.randrange(-30,30),rng.randrange(-30,30)
            d = rng.choice((1,-1))
            direction = "to" if d>0 else "downto"
            answer = translate(f"for j = {a} {direction} {b} {{ if j == 0 {{ continue }} print(j); nl() }}")
            expected = b"".join(f"{n}\n".encode() for n in range(a,b+d,d) if n)
            self.assertEqual(evaluate(proposal(answer),b""),(0,expected))

    def test_signed_boundaries(self):
        hi,lo = 2**63-1,-2**63
        ans = translate(f"""for j = {hi-1} to {hi} {{ print(j); nl() }}
for j from {lo+1} downto {lo} {{ print(j); nl(); continue }}""")
        expected = "".join(str(n)+"\n" for n in (hi-1,hi,lo+1,lo)).encode()
        self.assertEqual(screen(ans,[(b"",(0,expected))])[0]["status"],"MATCH")

    def test_nested_loops(self):
        ans = translate("""end = 4
for i from 1 to end {
  end = 7
  if i == 2 { continue }
  for j = 1 to 2 {
    k = 0
    while k < 2 { k++; continue }
    if j == 1 { continue }
    print(i*10+j); nl()
  }
}""")
        self.assertEqual(screen(ans,[(b"",(0,b"12\n32\n42\n"))])[0]["status"],"MATCH")

    def test_index_alias(self):
        ans = translate("""i = 12
for i = i-3 to i { print(i); nl() }""")
        self.assertEqual(evaluate(proposal(ans),b""),(0,b"9\n10\n11\n12\n"))

    def test_literal_and_declaration(self):
        ans = translate("""index = array of size 10
for x = 1 to 5 {
  if x == 3 or x == 5 { continue }
  index[x] = x
}
for x = 1 to 5 {
  print(index[x])
}
emit("array of size 4 # and or not")
""")
        self.assertEqual(evaluate(proposal(ans),b""),(0,b"12040array of size 4 # and or not"))

    def test_no_extension(self):
        for s in ("CLARIFY","UNSUPPORTED","PROGRAM\nfor i=0 to 4 { print(i) }"):
            self.assertRaises(ValueError,normalize,s)
        for s in ("for i=0 to token() { print(i) }","for i=0 to n { i++ }",
                  "for i=0 to n { for i = 1 to n { nl() } }",
                  "for i = 1 to n { proof_counted_2_end = 1 }",
                  "for i=0 to end { a = array of size 4; print(a[0]) }",
                  "for i=0 to x[0] { nl() }","for i=1 to 3 { missing",
                  "i = 42","stop"):
            with self.subTest(s=s):
                self.assertRaises(ValueError,translate,s)
