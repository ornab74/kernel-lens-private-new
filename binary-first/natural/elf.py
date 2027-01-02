"""Common Linux x86-64 container. Does not choose or encode machine instructions."""
from functools import lru_cache
from struct import pack

from shared import DATA, ENTRY, LIB, MAX_FILE, PAGE, align, check, library


def literal_data(strings):
    return pack("<I", len(strings)-1)+b"".join(pack("<I", len(s))+s for s in strings[1:])


def header(pool_size, text_size, library_size, state_size):
    text_offset = align(DATA+pool_size)
    service_offset = align(text_offset+text_size)
    state_address = LIB+align(library_size)
    layout = [
        (1, 4, 0, 0, DATA+pool_size, DATA+pool_size),
        (1, 5, text_offset, ENTRY, text_size, text_size),
        (1, 5, service_offset, LIB, library_size, library_size),
        (1, 6, 0, state_address, 0, state_size),
        (0x6474E551, 6, 0, 0, 0, 0),
    ]
    ident = b"\x7fELF\x02\x01\x01"
    result = pack("<16sHHIQQQIHHHHHH", ident, 3, 62, 1, ENTRY, 64, 0, 0, 64, 56, len(layout), 0, 0, 0)
    for tag, perm, offset, vaddr, f, m in layout:
        result += pack("<IIQQQQQQ", tag, perm, offset, vaddr, vaddr, f, m, PAGE if tag == 1 else 16)
    return result.ljust(DATA, b"\0")


@lru_cache(maxsize=1)
def services():
    return library()


def wrap(plan, text):
    lib, abi = services()
    check(0 < len(text) <= LIB-ENTRY, "code segment")
    pool = literal_data(plan.strings)
    prefix = header(len(pool), len(text), len(lib), abi["state_bytes"])+pool
    raw = prefix.ljust(align(len(prefix)), b"\0")+text.ljust(align(len(text)), b"\0")+lib
    check(len(raw) <= MAX_FILE, "file limit")
    return raw
