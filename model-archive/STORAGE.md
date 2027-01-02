# Verified GitHub storage checkpoint

The independent model branch is pinned at
[`f1a4f2a73a0deaacebf7418497c0ac2b668d96ec`](https://github.com/ornab74/kernel-lens-private-new/tree/f1a4f2a73a0deaacebf7418497c0ac2b668d96ec).
The [guide and restore command](../binary-first/natural/backup)
apply to this version. Its [manifest](../binary-first/natural/backup/manifest.json)
has SHA-256 `838abc7b1e8fc5d2c0b0c7ca14c229cf4f6228290d0c5c32450171b53583f844`.

| Material | Pieces | Exact size | Full SHA-256 |
|---|---:|---:|---|
| Qwen3 4B | 38 | 2,497,281,120 | `3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597` |
| Qwen3.5 9B | 85 | 5,680,522,464 | `03b74727a860a56338e042c4420bb3f04b2fec5734175f4cb9fa853daf52b7e8` |
| llama.cpp Linux build | 1 | 24,937,604 | `81ceae9d635a396eb11a4e4d57249a70f5a59861aa32b8f43ff191abae753ae3` |
| **Total** | **124** | **8,202,741,188** | |

## Checks performed on January 2, 2027

* All three original local files and every chunk matched the manifest.
  Full file digests matched the pinned upstream identities.
* A fresh GitHub clone with smudging disabled returned 124 pointers and
  passed `git lfs fsck --pointers`. Every object ID and expected length
  matched. An LFS negotiation from this empty local cache confirmed all
  124 objects already existed on the server, with zero bytes uploaded.
* The first and last pieces of each GGUF were read back from GitHub
  and verified by SHA-256. The entire runtime archive was restored from
  LFS, then read again by the verification command. This was a sampled
  download of the large weights to limit GitHub bandwidth. Only a full
  remote restore rechecks every downloaded byte.
* A fresh sparse checkout of main commit
  [`eae1fa80`](https://github.com/ornab74/kernel-lens-private-new/commit/eae1fa80b56de0c86146c734925cbff250855d3d)
  separately verified all 560 entries in the [main inventory](index.json),
  reading each from both the filesystem and the Git object database.

The storage checkpoint and the source checkpoint have different commit
histories. These checks establish what was stored. They do not establish
task accuracy, security or performance of any model.
