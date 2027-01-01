"""Execute only the lab's fixed classic-BPF format on a private socket pair."""
from ctypes import Structure, c_ushort, c_void_p, addressof, create_string_buffer
from socket import AF_UNIX, SOCK_DGRAM, SOL_SOCKET, socketpair
from struct import pack, unpack

from language import require


SO_ATTACH_FILTER = 26
SO_LOCK_FILTER = 44


class Program(Structure):
    _fields_ = [("length", c_ushort), ("filter", c_void_p)]


def record(version=1, length=256, level=6, device=3, event=27, reserved=0, serial=0):
    return (pack(">2sBBHBBQ", b"TK", version, level, device, event, reserved, serial)
            .ljust(length, b"~")[:length])


def admits(bits, packet):
    v, wide, high, many, more = bits
    if len(packet) != (256 if wide else 32):
        return False
    tag, version, severity, device, code, padding = unpack(">2sBBHBB", packet[:8])
    return (tag == b"TK" and version == 1+v and (5 if high else 2) <= severity <= 7
            and 1 <= device <= (64 if many else 16) and 1 <= code <= (32 if more else 8)
            and padding == 0)


def route(policy, packets):
    """For internally verified labels only. One receive per send prevents queue buildup."""
    require(len(policy) == 19*8, "telemetry size")
    data = create_string_buffer(policy)
    spec = Program(len(policy)//8, addressof(data))
    tx, rx = socketpair(AF_UNIX, SOCK_DGRAM)
    passes = []
    with tx, rx:
        rx.setsockopt(SOL_SOCKET, SO_ATTACH_FILTER, bytes(spec))
        rx.setsockopt(SOL_SOCKET, SO_LOCK_FILTER, 1)
        require(rx.getsockopt(SOL_SOCKET, SO_LOCK_FILTER) == 1, "filter not locked")
        rx.setblocking(False)
        tx.settimeout(2)
        for packet in packets:
            require(tx.send(packet) == len(packet), "short send")
            try:
                value = rx.recv(4096)
            except BlockingIOError:
                passes.append(False)
            else:
                require(value == packet, "altered frame")
                passes.append(True)
    return passes
