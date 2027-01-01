"""Deterministic positive, malformed, boundary and multi-record examples."""
from random import Random

from local_gate import record


def cases(key, bits, literal):
    test = Random(20270101)
    yield "empty", b""
    if key == "find":
        sep = b"\0" if bits[2] else b"\n"
        yield "no delimiter", literal
        yield "all bytes", bytes(range(256))*11 + literal.lower()
        yield "fold", sep.join([b"", literal, literal.upper(), literal.swapcase(), b"", b"x", literal*2])
        yield "ends", b"complete" + sep + b"last"
        yield "delimiter only", sep*2059
        for n in (4096, 65536):
            yield str(n), b"~"*(n-1)+literal+sep+b"^"*n+literal.swapcase()+sep
        yield "exact", literal+b"x"*(1048576-len(literal))+sep
        yield "over", literal+b"x"*1048576+sep
        yield "fragment", sep.join((literal+sep)*400 + b"B"*i for i in (4111, 5001))
        yield "random", sep.join(test.randbytes(i % 257) + (literal if i%7 == 0 else b"")
                                 for i in range(502))
    elif key == "sort":
        yield "extremes", b"-9223372036854775808\n+9223372036854775807\r\n+0\n-0\n+9\n-15\n6\n-17\n0010"
        yield "blank", b"2\n\n1\n\r\n+0\n0"
        yield "signs", b"-1\n+1\n1\n-0\n+0\n-0\n0\n0\n-1"
        for i, invalid in enumerate([b"+", b"-", b"1.0", b" 42", b"3 ", b"\r\r",
                                     b"9223372036854775808", b"-9223372036854775809",
                                     b"123\x00", b"\xff", b"0"*64+b"9"*21]):
            yield f"bad {i}", b"922\n"+invalid+b"\n"
        yield "leading zeros", b"3\n-"+b"0"*65921+b"40"
        yield "random", b"".join(f"{test.randrange(-(1<<63),1<<63)}\n".encode() for _ in range(5000))
        yield "repeats", b"-1\n0\n-5\n7\n9\n"*4099
    elif key == "http":
        yield "missing", b'garbage\n"\n""\n"\\" 500 1'
        yield "tails", b'"GET / HTTP/1.1" 200 -\r\ns "x" 304 0 extra\ns "q\\\"q" 404 23\tfail'
        yield "escaped", b'pre "a\\\\b\\\"x" 599 12\n"-" 100 4294967295\n"xyz" 200 53 with fields'
        yield "limits", b'"GET" 200 4294967295\n"p" 200 4294967295\n"S" 200 0000024'
        yield "all statuses", b"".join(f'lab "GET" {k} {k*k}\n'.encode() for k in range(100,600))
        for i, invalid in enumerate([b"", b'"x" 200 -x', b'"" 099 1', b'"GET" 600 1', b'"x" 200 4294967296',
                                     b'"" 000 1', b'"x" 200 -4', b'"x" 200 ', b'"" 209  7', b'"" 20x -']):
            yield f"bad {i}", b'"" 200 1\n'+invalid+b'\n"" 500 2'
        yield "boundary", b'A'*65535+b'"x" 400 1\n"z" 401 0'
        yield "mixed", b"".join(f's "GET /a HTTP/1.1" {test.randrange(100,600)} {test.randrange(100000)}\n'.encode()
                                for _ in range(4099))
    elif key == "png":
        for w, h in ((1, 1), (2, 3), (133, 109), (8192, 1), (1, 8192), (1365, 1), (256, 90)):
            yield f"{w}x{h}", (f"P6\n# colors\n{w} {h}\n255\n".encode()+test.randbytes(w*h*3))
        yield "whitespace", b"P6 \t#text\n0001 \t00001\n00255\n#\0\n"
        yield "extreme channels", b"P6\n256 1\n255\n"+bytes(range(256))*3
        for i, invalid in enumerate([b"P6", b"P3\n1 1\n255\nabc", b"P6\n8193 1\n255\nabc",
                                     b"P6\n1 1\n256\nabc", b"P6\n1 1\n255\nabcd", b"P6\t#comment\n",
                                     b"P6\n0 1\n255\nabc", b"P6\n+1 1\n255\nabc", b"P6 1 1 255 ab"]):
            yield f"bad {i}", invalid
    else:
        raise ValueError("unsupported type")


def frames(bits):
    a, b, c, d, e = bits
    ok = dict(version=a+1, length=256 if b else 32, level=5 if c else 2,
              device=64 if d else 16, event=32 if e else 8, reserved=0)
    for column in ("version", "level", "device", "event", "reserved"):
        for i in range(256):
            yield record(**{**ok, column: i})
    for i in (255, 256, 257, 4096, 65535):
        yield record(**{**ok, "device": i})
    for n in (0, 1, 7, 8, 15, 16, 31, 32, 33, 255, 256, 257, 4096):
        yield record(**{**ok, "length": n})
    original = record(**ok)
    for i in range(16):
        p = bytearray(original)
        p[i//8] ^= 1 << (i % 8)
        yield bytes(p)
    test = Random(72529)
    for _ in range(512):
        yield record(version=test.choice([1, 2]), length=test.choice([32, 256]),
                     level=test.randrange(9), device=test.randrange(74),
                     event=test.randrange(37), reserved=test.randrange(2))
