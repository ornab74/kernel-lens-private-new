# Check the upstream Linux source

The release replay with `--artifacts` verifies the detached upstream
signatures for all five source archives. It checks the compressed file
digest, streams the decompressed tar bytes to GnuPG, checks the exit
status of both programs and requires the full signing fingerprint.
The check uses a temporary keyring with automatic key retrieval disabled.

The signatures are the unmodified `linux-VERSION.tar.sign` files from
the [kernel.org Linux 6.x directory](https://cdn.kernel.org/pub/linux/kernel/v6.x/).
The Linux maintainers sign the uncompressed tar, so verifying the
signature on the compressed bytes would fail.

The trust decision is to accept the fingerprint listed for Greg
Kroah-Hartman in the [kernel.org verification instructions](https://www.kernel.org/signature.html#important-fingerprints).
Check it independently before relying on this repository.

```text
647F 2865 4894 E3BD 4571  99BE 38DB BDC8 6092 693E
```

The included public key is a minimal GnuPG export by that fingerprint
from [Ubuntu's public key server](https://keyserver.ubuntu.com/pks/lookup?op=get&search=0x647F28654894E3BD457199BE38DBBDC86092693E).
A key server is only a delivery mechanism. The fingerprint is pinned
separately. An offline check cannot learn of newer revocations.

To repeat a single verification after restoring a source archive,
run the following from the repository root with GnuPG and XZ Utils.

```sh
python3 -B -m hyperscale.signatures.verify 6.14.11 downloads/linux-field/linux-6.14.11.tar.xz
```

The upstream signatures cover the released Linux sources. They do
not certify these experimental edits, our compiler, the generated
images, the measurement logs or a deployment decision.
