"""Direct little-endian classic BPF labels. All jumps are bounded and forward."""
from struct import pack
from language import require


def encode(rows):
    data = bytearray()
    for pc, (op, t, f, k) in enumerate(rows):
        if op in (0x15, 0x25, 0x35):
            require(pc+1+max(t, f) < len(rows), "jump outside policy")
        data.extend(pack("<HBBI", op, t, f, k))
    return bytes(data)


def restrict():
    # x86-64 worker only. Wrong architectures terminate. All other denials
    # return EPERM. Linux consumes the low 32 bits of the file descriptor.
    allow = 0x7fff0000
    denied = 0x00050001
    return encode([
        (0x20, 0, 0, 4),             # 0 seccomp_data.arch
        (0x15, 1, 0, 0xc000003e),
        (0x06, 0, 0, 0x80000000),
        (0x20, 0, 0, 0),             # 3 seccomp_data.nr
        (0x15, 4, 0, 0),             # read -> 9
        (0x15, 5, 0, 1),             # write -> 11
        (0x15, 6, 0, 60),            # exit -> 13
        (0x15, 5, 0, 231),           # exit_group -> 13
        (0x06, 0, 0, denied),
        (0x20, 0, 0, 16),
        (0x15, 2, 3, 0),             # stdin
        (0x20, 0, 0, 16),
        (0x15, 0, 1, 1),             # stdout
        (0x06, 0, 0, allow),
        (0x06, 0, 0, denied),
    ])


def telemetry(bits):
    """Admission schema for a private AF_UNIX datagram pair. Network byte order."""
    version, large, high, many, events = bits
    return encode([
        (0x80, 0, 0, 0),                    # 0 exact length
        (0x15, 0, 16, (32, 256)[large]),
        (0x28, 0, 0, 0),                    # 2 "TK"
        (0x15, 0, 14, 0x544b),
        (0x30, 0, 0, 2),                    # 4 schema version
        (0x15, 0, 12, version+1),
        (0x30, 0, 0, 3),                    # 6 event level
        (0x35, 0, 10, (2, 5)[high]),
        (0x25, 9, 0, 7),
        (0x28, 0, 0, 4),                    # 9 device
        (0x35, 0, 7, 1),
        (0x25, 6, 0, (16, 64)[many]),
        (0x30, 0, 0, 6),                    # 12 event number
        (0x35, 0, 4, 1),
        (0x25, 3, 0, (8, 32)[events]),
        (0x30, 0, 0, 7),                    # 15 reserved
        (0x15, 0, 1, 0),
        (0x06, 0, 0, 0xffffffff),           # 17 accept complete message
        (0x06, 0, 0, 0),                    # 18 drop
    ])
