"""A closed x86-64 GUI vocabulary, a Linux ELF writer and its inverse.

The only variable operands are the names of three supported widgets,
one of five palettes and non-executable UTF-8 text. The interpreter,
import table and entry sequence are fixed. No assembly tool is invoked.
"""

from dataclasses import dataclass
from pathlib import Path
import struct

PAGE = 4096
PREFIX = 4 * PAGE
TEXT, DATA = PAGE, 2 * PAGE
META = 0x2b0
INTERP = b"/lib64/ld-linux-x86-64.so.2\0"
PALETTES = ("mint", "blue", "violet", "coral", "gold")
WIDGETS = ("message", "counter", "clock")
FLAGS = ("Py_IgnoreEnvironmentFlag", "Py_IsolatedFlag", "Py_NoSiteFlag",
         "Py_NoUserSiteDirectory", "Py_DontWriteBytecodeFlag")
IMPORTS = ("__libc_start_main", "Py_InitializeEx", "PySys_GetObject", "PyUnicode_FromString",
           "PyList_Insert", "PyImport_ImportModule", "PyObject_CallMethod", "Py_DecRef",
           "PyErr_Print", "PyLong_AsLong", "Py_FinalizeEx", *FLAGS)


@dataclass(frozen=True)
class Window:
    kind: str = "message"
    text: str = "hello proof"
    color: str = "mint"

    def __post_init__(self):
        if self.kind not in WIDGETS or self.color not in PALETTES:
            raise ValueError("Unsupported widget or palette")
        if (not isinstance(self.text, str) or not self.text.strip() or len(self.text) > 64
                or not self.text.isprintable()):
            raise ValueError("Choose a printable message of 1 to 64 characters")

    def calls(self):
        return (("palette", self.color), (self.kind, self.text), ("composer", "prompt"))


def pack(fmt, *fields):
    return struct.pack("<"+fmt, *fields)


def elf(spec, version=13):
    """Emit a PIE containing the CPython setup, native widget calls and teardown."""
    if type(spec) is not Window or version not in (10, 11, 12, 13):
        raise ValueError("Use a Proof window and a supported CPython minor version")
    blob = bytearray(PREFIX)
    labels = {}
    cursor = 0x300

    def constant(value, alignment=1):
        nonlocal cursor
        start = (cursor+alignment-1)//alignment*alignment
        cursor = start+len(value)
        if cursor > TEXT:
            raise ValueError("Constant pool full")
        blob[start:cursor] = value
        return start

    def string(value):
        if value not in labels:
            labels[value] = constant(value.encode()+b"\0")
        return labels[value]

    interpreter = constant(INTERP)
    python = f"libpython3.{version}.so.1.0"
    names = bytearray(b"\0")
    offsets = {}
    for name in ("libc.so.6", python, *IMPORTS):
        offsets[name] = len(names)
        names.extend(name.encode()+b"\0")
    strings = constant(names)
    symbols = bytes(24)+b"".join(pack("IBBHQQ", offsets[k], 17 if k in FLAGS else 18, 0, 0, 0, 0)
                                for k in IMPORTS)
    sym = constant(symbols, 8)
    # All symbols are imports. A one-bucket SysV hash table gives the dynamic symbol count.
    hashes = constant(pack("III", 1, len(IMPORTS)+1, 0)+bytes(4*(len(IMPORTS)+1)), 4)
    got = {k: DATA+8*i for i, k in enumerate(IMPORTS)}
    relocs = b"".join(pack("QQq", got[name], (i << 32) | 6, 0)
                      for i, name in enumerate(IMPORTS, 1))  # R_X86_64_GLOB_DAT
    rela = constant(relocs, 8)
    dynamic = b"".join(pack("QQ", tag, value) for tag, value in (
        (1, offsets["libc.so.6"]), (1, offsets[python]), (4, hashes), (5, strings),
        (6, sym), (10, len(names)), (11, 24), (7, rela), (8, len(relocs)), (9, 24),
        (0x6ffffffb, 0x08000001), (0, 0)))  # PIE, resolve all imports now
    dyn = DATA+256
    blob[dyn:dyn+len(dynamic)] = dynamic

    code, references = bytearray(), []

    def pos():
        return TEXT+len(code)

    def emit(hex_bytes):
        code.extend(bytes.fromhex(hex_bytes))

    def relative(opcode, target):
        emit(opcode)
        references.append((pos(), target))
        code.extend(bytes(4))

    def call(name):
        relative("ff15", got[name])

    def pointer_ok():
        emit("4885c0")
        relative("0f84", "failed")

    def release():
        emit("4889c7")  # Only new, non-null references are decremented.
        call("Py_DecRef")

    # SysV process entry invokes libc with a regular main(argc, argv).
    emit("31ed 4989d1 5e 4889e2 4883e4f0 50 54 4531c0 31c9")
    relative("488d3d", "main")
    call("__libc_start_main")
    emit("f4")
    targets = {"main": pos()}
    emit("4154 4155 4883ec08")
    for flag in FLAGS:
        relative("488b05", got[flag])
        emit("c70001000000")
    emit("31ff")
    call("Py_InitializeEx")
    relative("488d3d", string("path"))
    call("PySys_GetObject")
    pointer_ok()
    emit("4989c4")
    relative("488d3d", string("/proc/self/exe"))
    call("PyUnicode_FromString")
    pointer_ok()
    emit("4989c5 4889c2 31f6 4c89e7")
    call("PyList_Insert")
    emit("85c0")
    relative("0f85", "failed")
    emit("4c89ef")
    call("Py_DecRef")
    relative("488d3d", string("proof_runtime"))
    call("PyImport_ImportModule")
    pointer_ok()
    emit("4989c4")  # r12 holds the Python module across native calls.

    # The program itself. Each widget is a native call with one literal argument.
    start = pos()
    for method, argument in spec.calls():
        emit("4c89e7")
        relative("488d35", string(method))
        relative("488d15", string("s"))
        relative("488d0d", string(argument))
        emit("31c0")
        call("PyObject_CallMethod")
        pointer_ok()
        release()
    stop = pos()
    emit("4c89e7")
    relative("488d35", string("finish"))
    emit("31d2 31c0")
    call("PyObject_CallMethod")
    pointer_ok()
    emit("4989c5 4889c7")
    call("PyLong_AsLong")
    emit("4989c4 4c89ef")
    call("Py_DecRef")
    relative("e9", "finalize")
    targets["failed"] = pos()
    call("PyErr_Print")
    emit("41bc01000000")
    targets["finalize"] = pos()
    call("Py_FinalizeEx")
    emit("85c0 b878000000 410f44c4 4883c408 415d 415c c3")
    if pos() >= DATA:
        raise ValueError("Unexpected program size")
    for address, target in references:
        dest = targets[target] if isinstance(target, str) else target
        struct.pack_into("<i", code, address-TEXT, dest-address-4)
    blob[TEXT:pos()] = code
    struct.pack_into("<8sIII", blob, META, b"PROOFv1\0", version, start, stop)

    # Annotate the real machine-code interval for ordinary readelf and objdump tools.
    sections = [
        (".interp", 1, 2, interpreter, len(INTERP), 0, 0, 1, 0),
        (".dynstr", 3, 2, strings, len(names), 0, 0, 1, 0),
        (".dynsym", 11, 2, sym, len(symbols), 2, 1, 8, 24),
        (".hash", 5, 2, hashes, 12+4*(len(IMPORTS)+1), 3, 0, 4, 4),
        (".rela.dyn", 4, 2, rela, len(relocs), 3, 0, 8, 24),
        (".rodata", 1, 2, rela+len(relocs), cursor-rela-len(relocs), 0, 0, 1, 0),
        (".text", 1, 6, TEXT, start-TEXT, 0, 0, 16, 0),
        (".proofui", 1, 6, start, stop-start, 0, 0, 1, 0),
        (".finish", 1, 6, stop, pos()-stop, 0, 0, 1, 0),
        (".got", 1, 3, DATA, len(IMPORTS)*8, 0, 0, 8, 8),
        (".dynamic", 6, 3, dyn, len(dynamic), 2, 0, 8, 16),
    ]
    section_names = ("\0"+"\0".join(s[0] for s in sections)+"\0.shstrtab\0").encode()
    snames, shoff = 3*PAGE, 3*PAGE+256
    blob[snames:snames+len(section_names)] = section_names
    sections.append((".shstrtab", 3, 0, snames, len(section_names), 0, 0, 1, 0))
    for i, (name, kind, flags, offset, size, link, info, align, unit) in enumerate(sections, 1):
        struct.pack_into("<IIQQQQIIQQ", blob, shoff+64*i, section_names.index(name.encode()+b"\0"),
                         kind, flags, offset if flags else 0, offset, size, link, info, align, unit)
    ph = [(6, 4, 64, 8*56, 8), (3, 4, interpreter, len(INTERP), 1),
          (1, 4, 0, PAGE, PAGE), (1, 5, TEXT, PAGE, PAGE), (1, 6, DATA, PAGE, PAGE),
          (2, 6, dyn, len(dynamic), 8), (0x6474e551, 6, 0, 0, 16),
          (0x6474e552, 4, DATA, PAGE, 1)]
    for i, (kind, flags, ptr, size, align) in enumerate(ph):
        struct.pack_into("<IIQQQQQQ", blob, 64+56*i, kind, flags, ptr, ptr, ptr, size, size, align)
    struct.pack_into("<16sHHIQQQIHHHHHH", blob, 0, b"\x7fELF\x02\x01\x01", 3, 62, 1, TEXT,
                     64, shoff, 0, 64, 56, len(ph), 64, len(sections)+1, len(sections))
    return bytes(blob)


def decode(data):
    """Read the actual RIP-relative operands. Only an exact re-encoding is accepted."""
    if len(data) < PREFIX:
        raise ValueError("Truncated Proof image")
    magic, version, start, stop = struct.unpack_from("<8sIII", data, META)
    if magic != b"PROOFv1\0" or not TEXT <= start < stop <= DATA or stop-start != 3*50:
        raise ValueError("This is not a supported Proof image")

    def literal(address):
        offset = address+7+struct.unpack_from("<i", data, address+3)[0]
        if not 0x300 <= offset < TEXT:
            raise ValueError("Invalid literal offset")
        return data[offset:data.index(b"\0", offset, TEXT)].decode()

    calls = tuple((literal(k+3), literal(k+17)) for k in range(start, stop, 50))
    spec = Window(calls[1][0], calls[1][1], calls[0][1])
    if spec.calls() != calls or elf(spec, version) != data[:PREFIX]:
        raise ValueError("Noncanonical native program")
    return spec, version


def save(path, image):
    """Never overwrite a file, including a previous export."""
    path = Path(path).expanduser()
    with path.open("xb") as stream:
        stream.write(image)
    path.chmod(0o755)
