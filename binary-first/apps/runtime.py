"""Literal process startup, checked streaming I/O and rendering for training files."""
from language import FILE, POLICY, require
from policy import restrict
from wire import File, terminate


OUT = 8192
IN = 0x14000
LINE = 1 << 20
DATA = 0x130000
SMALL = 4096
BIG = 65536
CHUNKS = (SMALL, BIG)
MIB = 1 << 20
PAD = "90"*5


def start(chunk, memory):
    require(chunk in CHUNKS and DATA >= IN+LINE+BIG, "buffer layout")
    f = File(FILE, memory-OUT)
    # prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0). Set a per-thread seccomp
    # filter. The sock_fprog points into the separate read-only page.
    f.add("b89d000000 bf26000000 be01000000 31d2 4531d2 4531c0 0f05 85c0",
          ("0f85", "unavailable"),
          "498d87", POLICY, "50 68", len(restrict())//8,
          "b83d010000 bf01000000 31f6 4889e2 0f05 4883c410 85c0",
          ("0f85", "unavailable"),
          # Verify an innocuous, ordinarily available syscall now returns EPERM.
          "b827000000 0f05 4883f8ff", ("0f85", "unavailable"),
          "498daf", OUT, "488d9d", chunk, ("e9", "begin"))
    terminate(f)
    # r15 = image, rbp = write cursor, rbx = end. r8..r10 and r12..r15
    # survive all emitters. The kernel can interrupt or shorten either transfer.
    f.block("input", "31c0 31ff 0f05 4883f8fc", ("0f84", "input"),
            "4885c0", ("0f88", "io_error"), "c3")
    f.block("flush", "498db7", OUT, "4889ea 4829f2", ("0f84", "flushed"))
    f.block("write", "b801000000 bf01000000 0f05 4883f8fc", ("0f84", "write"),
            "4885c0", ("0f8e", "io_error"), "4801c6 4829c2", ("0f85", "write"))
    f.block("flushed", "498daf", OUT, "c3")
    f.block("done", ("e8", "flush"), ("e9", "ok"))
    f.block("nl", "b00a")
    f.block("char", "884500 48ffc5 4839dd", ("0f84", "flush"), "c3")
    # Append rdx bytes from rsi. Flush full blocks in order, preserving
    # the rest of a large record across system calls.
    f.block("append", "4885d2", ("0f84", "appended"))
    f.block("piece", "4889d9 4829e9 4839d1 480f47ca 4829ca 4889ef f3a4 4889fd",
            "4839dd", ("0f85", "appended"), "56 52", ("e8", "flush"),
            "5a 5e 4885d2", ("0f85", "piece"))
    f.block("appended", "c3")
    # Unsigned decimal conversion in a 32-byte stack buffer.
    f.block("decimal", "4883ec20 488d742420 b90a000000")
    f.block("digit", "31d2 48f7f1 80c230 48ffce 8816 4885c0", ("0f85", "digit"),
            "488d542420 4829f2", ("e8", "append"), "4883c420 c3")
    return f


def lines(f, chunk, delim=10):
    # r14 points to the first byte of a partial line, r12 to the next
    # unscanned byte and r13 one past the last valid byte.
    f.block("stream", "4d8db7", IN, "4d89f5")
    f.block("refill", "4c89e9 4c29f1 4881f9", LINE, ("0f87", "invalid"),
            "4c89f6 4d8db7", IN, "4c89f7 f3a4 4989fc 4889fe ba", chunk,
            ("e8", "input"), "4d89e5 4885c0", ("0f84", "tail"), "4901c5")
    f.block("scan", "4c89e9 4c29e1", ("0f84", "refill"), "4c89e7 b0", bytes([delim]),
            "f2ae", ("0f85", "refill"), "4989fc 488d77ff 4c89f7 4889f0 4829f8 483d",
            LINE, ("0f87", "invalid"), ("e8", "record"), "4d89e6", ("e9", "scan"))
    f.block("tail", "4d39ee", ("0f84", "finish"), "4c89f7 4c89ee", ("e8", "record"),
            ("e9", "finish"))


def image(f, extra=b""):
    data = (bytes(POLICY-4096)+restrict()).ljust(256, b"\0")+extra
    require(len(data) <= FILE-4096, "extra data too long")
    return f.finish(data.ljust(FILE-4096, b"\0"))
