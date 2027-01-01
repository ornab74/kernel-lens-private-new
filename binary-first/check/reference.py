"""The same bounded acceptance test with the existing independent reader."""

from pathlib import Path
import sys
import tarfile


sys.path.insert(0, str(Path(__file__).resolve().parent.parent/"lanes"))
import review  # noqa: E402


def accepts(message):
    """Without unpacking to disk, compare every file to its requested curve."""
    if type(message) is not bytes:
        return False
    count, rest = divmod(len(message)-1024, 1792)
    if rest or not 1 <= count <= 256 or message[-1024:] != bytes(1024):
        return False
    for i in range(count):
        start = count*256+i*1536
        size = int.from_bytes(message[start+608:start+616], "little")
        if not 777 <= size <= 869:
            return False
        header = tarfile.TarInfo(f"filter-{i+1:03}")
        header.mode, header.size = 0o700, size
        if message[start:start+512] != header.tobuf(format=tarfile.USTAR_FORMAT):
            return False
        record = message[start+512:start+1536]
        if record[size:] != bytes(1024-size):
            return False
        try:
            ops, packed = review.decode(record[:size])
        except ValueError:
            return False
        if not packed or not ops or any(k in ("and","or") or n == 0 for k,n in ops):
            return False
        if review.curve(ops) != message[256*i:256*(i+1)]:
            return False
    return True


if __name__ == "__main__":
    try:
        data = sys.stdin.buffer.read(1792*256+1025)
    except OSError:
        raise SystemExit(1)
    raise SystemExit(0 if accepts(data) else 2)
