"""Package the trained byte model as a freestanding SSE2 predictor for Linux."""
import argparse
import json
from struct import pack

from fit import sha, train
from language import FILE, LANGUAGE, LITERAL, PROMPT, ROOT, WRITER, require
from wire import File, PAGE, terminate


WORD = 32
ROW = 16 + 10*WORD
SPACE = 16384


def parameters(models):
    table = bytearray()
    matrices = bytearray()
    start = PAGE + (len(models)+1)*ROW
    for key, pairs in LANGUAGE.items():
        model = models[key]
        n = len(model)//12
        require(0 < n <= FILE and n % 8 == 0 and len(model) == 12*n, "wrong model size")
        table += pack("<4I", n, start+len(matrices), key == "find", 0)
        for pair in pairs:
            for phrase in pair:
                word = phrase.encode("ascii")
                require(0 < len(word) < WORD, "invalid phrase")
                table += (bytes([len(word)]) + word).ljust(WORD, b"\0")
        matrices += model
    table += bytes(ROW)
    require(len(table)+PAGE == start and not start % 16, "unaligned data")
    return bytes(table + matrices)


def build(models):
    data = parameters(models)
    size = PAGE+len(data)
    src = (size+PAGE-1) & -PAGE
    dest = src+4096
    f = File(size, SPACE)
    # One prompt on stdin. Reject embedded extra lines or a partial oversized prompt.
    f.add("4d8da7", src, "4d89e5 4d8db7", dest, "498dac24", PROMPT)
    f.block("read", "4889ea 4c29ea", ("0f84", "invalid"),
            "31c0 31ff 4c89ee 0f05 4883f8fc", ("0f84", "read"),
            "4885c0", ("0f88", "io_error"), ("0f84", "trim"), "4901c5", ("e9", "read"))
    f.block("trim", "4d39ec", ("0f84", "invalid"), "41807dff0a", ("0f85", "start"),
            "49ffcd 4d39ec", ("0f84", "invalid"), "41807dff0d", ("0f85", "start"), "49ffcd")
    f.block("start", "498d9f", PAGE)
    f.block("row", "833b00", ("0f84", "invalid"), "4d89e0 4c8d4b10 4531d2 41bb01000000")
    # Each pair of phrases contributes a single -1 or +1 feature. The
    # fixed-width dictionary is separate from the numerical model.
    f.block("slot", ("e8", "match"), ("0f84", "found"), "4983c120",
            ("e8", "match"), ("0f85", "next"), "4509da 4983e920")
    f.block("found", "4989f8 4983c140 4501db 4183fb20", ("0f82", "slot"),
            "837b0800", ("0f85", "literal"), "4d39e8", ("0f84", "project"))
    f.block("next", "4881c3", ROW, ("e9", "row"))
    f.block("match", "410fb609 498d7101 4c89c7 f3a6 c3")
    # 1..63 printable ASCII bytes. The payload can never overlap the code.
    f.block("literal", "664181383a20", ("0f85", "invalid"),
            "4983c002 4c89e9 4c29c1 48ffc9 4883f93e", ("0f87", "invalid"), "4c89c6")
    f.block("safe", "ac 2c20 3c5e", ("0f87", "invalid"), "4c39ee", ("0f82", "safe"))
    # Dense, signed integer regression for eight adjacent bytes at once.
    # For each feature its coefficient is added when true and subtracted
    # when false. Arithmetic right shift removes the fixed factor of two.
    f.block("project", "8b5304 4c01fa 8b0b 4c89f7")
    f.block("tile", "660f6f02")
    for j in range(5):
        offset = bytes([16*(j+1)])
        f.add("41f6c2", bytes([1 << j]), ("0f84", "minus"+str(j)),
              "660ffd42", offset, ("e9", "after"+str(j)))
        f.block("minus"+str(j), "660ff942", offset)
        f.block("after"+str(j))
    f.add("660f71e001 660f67c0 660fd607 4883c260 4883c708 83e908", ("0f85", "tile"),
          "837b0800", ("0f84", "emit"),
          "498dbe", LITERAL, "4c89e9 4c29c1 880f 48ffc7 4c89c6 f3a4")
    f.block("emit", "8b13 4c89f6")
    f.block("write", "b801000000 bf01000000 0f05 4883f8fc", ("0f84", "write"),
            "4885c0", ("0f8e", "io_error"), "4801c6 4829c2", ("0f85", "write"),
            ("e9", "ok"))
    terminate(f)
    return f.finish(data), len(f.raw)-320


SOURCES = ("access.py", "fit.py", "integer.py", "language.py", "picture.py",
           "policy.py", "runtime.py", "search.py", "wire.py", "writer.py")


def fit_writer():
    models, labels = train()
    raw, instructions = build(models)
    summary = {
        "version": 1, "target": "x86_64-linux", "method": "effect-coded byte OLS",
        "training_parity": 0, "families": labels,
        "writer": sha(raw), "writer_bytes": len(raw), "writer_instruction_bytes": instructions,
        "sources": {s: sha((ROOT/s).read_bytes()) for s in SOURCES},
    }
    return raw, (json.dumps(summary, indent=2, sort_keys=True)+"\n").encode()


def run(create):
    raw, summary = fit_writer()
    for path, content in ((WRITER, raw), (ROOT/"training.json", summary)):
        if create and not path.exists():
            with path.open("xb") as f:
                f.write(content)
            if path == WRITER:
                path.chmod(0o755)
        require(path.read_bytes() == content, "output changed: "+path.name)
    print("Verified", len(raw), "bytes", sha(raw))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--create", action="store_true")
    run(parser.parse_args().create)
