"""Active learning of a small byte transducer from input-output and equivalence queries."""

from collections import deque
from dataclasses import dataclass
from hashlib import sha256
import re
from struct import pack


ALPHABET = bytes(range(256))
DROP, COPY = -1, 256
NAMES = ("lines", "spaces", "paragraphs")
MAX_STATES = 8


def require(ok, message):
    if not ok:
        raise ValueError(message)


def answer(name, data):
    """Membership oracle. This Python definition is never translated into native code."""
    require(name in NAMES and isinstance(data, bytes), "unknown example language")
    if name == "spaces":
        return re.sub(b"[ \t]+", b" ", data)
    normalized = data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    return normalized if name == "lines" else re.sub(b"\n{3,}", b"\n\n", normalized)


def reference(name, state, byte):
    """Independently specified step function for the equivalence teacher."""
    if name == "spaces":
        if byte in (9, 32):
            return 1, DROP if state else 32
        return 0, byte
    if name == "lines":
        if byte == 13:
            return 1, 10
        return 0, DROP if byte == 10 and state else byte
    require(name == "paragraphs", "unknown language")
    count, previous_cr = divmod(state, 2)
    if byte == 10 and previous_cr:
        return 2*count, DROP
    if byte in (10, 13):
        return 2*min(2, count+1)+int(byte == 13), 10 if count < 2 else DROP
    return 0, byte


@dataclass(frozen=True)
class Machine:
    rows: tuple

    def __post_init__(self):
        require(type(self.rows) is tuple and 1 <= len(self.rows) <= MAX_STATES, "state bound")
        for row in self.rows:
            require(type(row) is tuple and len(row) == 256, "incomplete byte domain")
            for s, v in row:
                require(type(s) is int and 0 <= s < len(self.rows) and type(v) is int and
                        DROP <= v <= 255, "invalid transition")

    def step(self, state, byte):
        return self.rows[state][byte]

    def run(self, word):
        out = bytearray()
        state = 0
        for x in word:
            state, y = self.rows[state][x]
            if y != DROP:
                out.append(y)
        return bytes(out)

    def checksum(self):
        return sha256(b"".join(pack("<Bh", s, y) for row in self.rows for s, y in row)).hexdigest()

    def intervals(self):
        """Disjoint exhaustive ranges. The lower endpoint is one past the previous upper."""
        result = []
        for row in self.rows:
            rules = []
            for x, (s, y) in enumerate(row):
                act = COPY if y == x else y
                if rules and rules[-1][1:] == (s, act):
                    rules[-1] = (x, s, act)
                else:
                    rules.append((x, s, act))
            result.append(tuple(rules))
        return tuple(result)


def compare(left, right):
    """Exhaust the reachable product graph or return a shortest differing input."""
    queue = deque([(0, 0, b"")])
    seen = {(0, 0)}
    arcs = 0
    while queue:
        u, v, path = queue.popleft()
        for x in ALPHABET:
            arcs += 1
            a, y = left(u, x)
            b, z = right(v, x)
            if y != z:
                return path+bytes([x]), len(seen), arcs
            if (a, b) not in seen:
                queue.append((a, b, path+bytes([x])))
                seen.add((a, b))
    return None, len(seen), arcs


def learn(query, disagree):
    """Only query strings and counterexamples are visible to this learner."""
    samples, suffixes, witnesses = {}, [], []

    def ask(word):
        if word not in samples:
            samples[word] = query(word)
        return samples[word]

    def continuation(word, suffix):
        before = ask(word)
        after = ask(word+suffix)
        require(after.startswith(before) and len(after)-len(before) <= len(suffix),
                "requires delayed or expanding output")
        return after[len(before):]

    def signature(word):
        return tuple(continuation(word, suffix) for suffix in suffixes)

    require(ask(b"") == b"", "nonempty initial output")
    for _ in range(MAX_STATES+1):
        paths = [b""]
        labels = {signature(b""): 0}
        rows = []
        for word in paths:  # Breadth-first closure adds access strings to the end.
            row = []
            for x in ALPHABET:
                symbol = bytes([x])
                emission = continuation(word, symbol)
                nxt = word+symbol
                key = signature(nxt)
                if key not in labels:
                    require(len(paths) < MAX_STATES, "state budget exhausted")
                    labels[key] = len(paths)
                    paths.append(nxt)
                row.append((labels[key], emission[0] if emission else DROP))
            rows.append(tuple(row))
        candidate = Machine(tuple(rows))
        witness = disagree(candidate)
        if witness is None:
            require(all(candidate.run(k) == v for k, v in samples.items()), "inconsistent teachers")
            history = sha256()
            for word, output in sorted(samples.items()):
                history.update(pack("<II", len(word), len(output))+word+output)
            return candidate, {"membership_queries": len(samples), "query_sha256": history.hexdigest(),
                               "equivalence_queries": len(witnesses)+1, "witnesses": witnesses,
                               "access": [p.hex() for p in paths], "suffixes": [s.hex() for s in suffixes],
                               "states": len(rows), "transitions": len(rows)*256,
                               "machine_sha256": candidate.checksum()}
        require(0 < len(witness) <= 2*MAX_STATES and candidate.run(witness) != ask(witness),
                "invalid witness")
        witnesses.append({"states": len(rows), "input": witness.hex(), "actual": candidate.run(witness).hex(),
                          "expected": ask(witness).hex()})
        old = len(suffixes)
        for i in range(1, len(witness)):
            if witness[i:] not in suffixes:
                suffixes.append(witness[i:])
        require(len(suffixes) > old, "no distinguishing suffix")
    raise ValueError("no agreement within budget")


def infer(name):
    return learn(lambda w: answer(name, w),
                 lambda m: compare(m.step, lambda s, x: reference(name, s, x))[0])
