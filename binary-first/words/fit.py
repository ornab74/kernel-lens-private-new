"""Identify literal native bits from short text and a handful of numeric probes."""

from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
import re
import sys


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"lab"))
from pixels import require  # noqa: E402
import raster  # noqa: E402


TRAINING = HERE/"examples.txt"
WRITER = HERE/"proof-words"
ON, OFF = 8, 9
PROBES = (85, 102, 120, 128)
LIMIT = 511


@dataclass(frozen=True)
class Field:
    size: int
    numeric: bool
    selectors: bytes

    def predict(self, operand):
        require(self.numeric == (operand is not None), "operand mismatch")
        inputs = (operand or 0) | (1 << ON)
        word = sum(((inputs >> k) & 1) << i for i, k in enumerate(self.selectors))
        return word.to_bytes(8, "little")[:self.size]


def infer(observations):
    """Return a predictor only when every output bit has a unique explanation."""
    sizes = {len(y) for number, y in observations}
    numeric = {number is not None for number, y in observations}
    if len(sizes) != 1 or len(numeric) != 1:
        return None
    has_number, = numeric
    columns = range(10) if has_number else (ON, OFF)
    rows = [((n or 0) | (1 << ON), int.from_bytes(y, "little")) for n, y in observations]
    selectors = []
    for index in range(64):
        matches = [k for k in columns if all((x >> k ^ y >> index) & 1 == 0 for x, y in rows)]
        if len(matches) != 1:
            return None
        selectors.append(matches[0])
    return Field(sizes.pop(), has_number, bytes(selectors))


def examples():
    for row in TRAINING.read_text(encoding="ascii").splitlines():
        raw, phrase = row.split(" ", 1)
        body = bytes.fromhex(raw)
        require(0 < len(body) <= 8, "invalid label length")
        yield phrase.encode("ascii"), body


def tokenize(text):
    require(type(text) is bytes and 0 < len(text) <= LIMIT, "invalid prompt size")
    require(re.fullmatch(rb"[a-zA-Z0-9 \r\n\t]+", text), "unknown character")
    tokens = text.lower().decode("ascii").split()
    require(tokens and all(0 < len(w) < 16 for w in tokens), "invalid token")
    return tokens


def train():
    seen = defaultdict(list)
    for phrase, code in examples():
        words = tokenize(phrase)
        numbers = [int(w) for w in words if w.isdigit()]
        require(len(numbers) <= 1 and set(numbers) <= set(PROBES), "unregistered training argument")
        for w in words:
            if w.isalpha():
                require(w != "then", "reserved separator")
                seen[w].append((numbers[0] if numbers else None, code))
    model = {w: infer(rows) for w, rows in sorted(seen.items())}
    # A context word must have demonstrably conflicting labels, not just too few probes.
    for w, rows in seen.items():
        if model[w] is None:
            require(len(set(rows)) > len({n for n, y in rows}), "underdetermined word "+w)
    for phrase, expected in examples():
        require(predict(model, phrase) == expected, "failed training example")
    return model


def predict(model, prompt):
    output, field, operand, clauses = bytearray(), None, None, 0
    for w in tokenize(prompt)+["then"]:
        if w == "then":
            require(clauses < 4 and field is not None, "missing or excess command")
            output.extend(field.predict(operand))
            field, operand, clauses = None, None, clauses+1
        elif w.isdigit():
            require(w[0] != "0" and operand is None and 1 <= int(w) <= 255, "invalid number")
            operand = int(w)
        else:
            require(w in model, "unrecognized word")
            if model[w] is not None:
                require(field is None, "two operations in one clause")
                field = model[w]
    return bytes(output)


def image(body):
    require(type(body) is bytes and 0 < len(body) <= 32, "invalid body length")
    # An independent grammar check after prediction. It never chooses bits.
    legal = (rb"(?:\xf6\xd0|\xd0\xe8|\x00\xc0\x19\xd2\x08\xd0|"
             rb"\x04[^\x00]\x19\xd2\x08\xd0|\x2c[^\x00]\x19\xd2\xf6\xd2\x20\xd0){1,4}")
    require(re.fullmatch(legal, body), "unrecognized grayscale instruction")
    return raster.header(515+len(body))+raster.stub()+b"\x89\xf8"+body+b"\xc3"
