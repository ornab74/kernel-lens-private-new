"""A standalone native writer for the one fixed lookup-table executable."""

from pathlib import Path
from raster import DATA, ENTRY, TABLE_PREFIX, header


# One input record is a 256-byte tone curve. Write the immutable executable
# prefix and that record to stdout. Only the non-executable data page varies.
# Preserve complete records on short reads or writes. Fail on an incomplete
# last record. The consumer splits the output stream every 4,352 bytes.
PROGRAM = bytes.fromhex("""
    4881ec00010000
    4531e4
    31c0 31ff 4a8d3424 ba00010000 4c29e2 0f05
    4885c0 7837 742a 4901c4 4981fc00010000 72db
    be00104000 ba00100000 e826000000
    4889e6 ba00010000 e819000000 ebba
    31ff 4d85e4 400f95c7 eb05
    bf01000000 b83c000000 0f05
    bf01000000 b801000000 0f05 4885c0 7ee3 4801c6 4829c2 75ec c3
""")
RECORD = DATA+256
IMAGE = (header(ENTRY+len(PROGRAM), len(TABLE_PREFIX))+PROGRAM).ljust(DATA, b"\0")+TABLE_PREFIX


if __name__ == "__main__":
    target = Path(__file__).with_name("proof-factory")
    if target.exists():
        if target.read_bytes() != IMAGE:
            raise ValueError("Unexpected factory image")
    else:
        with target.open("xb") as f:
            f.write(IMAGE)
        target.chmod(0o755)
    print("Verified", target.name, len(IMAGE), "bytes")
