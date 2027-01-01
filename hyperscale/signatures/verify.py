"""Check the signed, uncompressed tar stream against a pinned maintainer key."""

import argparse
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from ..crossseries import design as cross
from ..forward import design as forward
from ..transport import design as second
from ..unseen.design import RELEASES, require
from ..unseen.records import digest
from ..workloads import design as workloads


ROOT = Path(__file__).resolve().parent
SOURCES = {**RELEASES, **second.SOURCES, **forward.SOURCES, **cross.SOURCES, **workloads.SOURCES}
PUBLIC = ROOT/"release-signer.gpg"
KEY_HASH = "acd713ad5bd4e788a326393df87abe1e8f7064b790ea6aefb65e9f8110a281cc"
FINGERPRINT = "647F28654894E3BD457199BE38DBBDC86092693E"


def signature(version):
    require(version in SOURCES, "unknown upstream version")
    return ROOT/f"linux-{version}.tar.sign"


def receipt(version, date):
    require(digest(PUBLIC) == KEY_HASH and re.fullmatch(r"\d{4}-\d{2}-\d{2}", date),
            "changed signer key or malformed date")
    return {"source_sha256": SOURCES[version], "signature_sha256": digest(signature(version)),
            "public_key_sha256": KEY_HASH, "signing_key": FINGERPRINT, "signature_date": date}


def validate(status):
    lines = [line.split() for line in status.decode("ascii").splitlines()]
    signed = [row for row in lines if row[:2] == ["[GNUPG:]", "VALIDSIG"]]
    require(len(signed) == 1 and len(signed[0]) == 12
            and signed[0][2] == signed[0][-1] == FINGERPRINT
            and not any(row[1] in ("BADSIG", "ERRSIG", "REVKEYSIG", "EXPKEYSIG", "EXPSIG")
                        for row in lines if len(row) > 1), "unexpected Linux signer or signature status")
    return signed[0][3]


def verify(version, archive):
    proof = signature(version)
    require(digest(PUBLIC) == KEY_HASH and digest(archive) == SOURCES[version],
            "unexpected signing key or source archive")
    with TemporaryDirectory() as tmp:
        public = Path(tmp)/"maintainer.gpg"
        public.write_bytes(PUBLIC.read_bytes())
        command = ["gpg", "--no-options", "--batch", "--no-auto-key-retrieve", "--no-autostart",
                   "--homedir", tmp, "--no-default-keyring", "--keyring", str(public),
                   "--status-fd", "1", "--verify", str(proof), "-"]
        with subprocess.Popen(["xz", "-dc", "--", archive], stdout=subprocess.PIPE) as stream:
            checked = subprocess.run(command, stdin=stream.stdout, capture_output=True)
            stream.stdout.close()
            require(stream.wait() == 0 and checked.returncode == 0,
                    "upstream signature verification failed for "+version)
        return receipt(version, validate(checked.stdout))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", choices=SOURCES)
    parser.add_argument("archive", type=Path)
    print(verify(**vars(parser.parse_args())))
