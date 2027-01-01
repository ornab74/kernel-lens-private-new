"""Portable fallback for users with a different CPython minor version."""

import sys
from pathlib import Path

from native import PREFIX, decode
from proof_runtime import run


if __name__ == "__main__":
    try:
        raw = Path(sys.argv[0]).read_bytes()
        spec, version = decode(raw)
        raise SystemExit(run(spec, version, raw[PREFIX:], sys.argv[1:]))
    except (ValueError, OSError, ImportError) as err:
        print(f"Proof could not finish. {err}", file=sys.stderr)
        raise SystemExit(2)
