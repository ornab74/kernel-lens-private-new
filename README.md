# Proof model backup

The two large language models used by the project are **Qwen3-4B-Instruct-2507**
for the development pilot and **Qwen3.5-9B** for the main experiments.
Both are the Q4_K_M builds published by Unsloth. These are the original
inference weights. The project did not fine-tune these two downloads.
Its smaller, locally fitted instruction and action models are in
[the main code tree](https://github.com/ornab74/kernel-lens-private-new/tree/main/binary-first/natural).
We found no separate 3B or 7B checkpoint in this workspace.

| Restored name | Bytes | Git LFS pieces | Origin |
|---|---:|---:|---|
| `q4.gguf` | 2,497,281,120 | 38 | [4B Q4_K_M](https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF/tree/a06e946bb6b655725eafa393f4a9745d460374c9) |
| `q9.gguf` | 5,680,522,464 | 85 | [9B Q4_K_M](https://huggingface.co/unsloth/Qwen3.5-9B-GGUF/tree/3885219b6810b007914f3a7950a8d1b469d598a5) |
| `llama.tar.gz` | 24,937,604 | 1 | [llama.cpp b13895](https://github.com/ggml-org/llama.cpp/releases/tag/b13895) |

[manifest.json](manifest.json) contains the pinned URLs, file lengths,
full SHA-256 hashes and every piece digest. The LFS storage branch is
separate from `main` so normal source checkouts skip these downloads.
The archived files are byte-for-byte copies. No prompt, report or C
source has been appended to the weights.

## Restore from the storage branch

Use a trusted checkout with Git LFS and Python 3. Cloning with automatic
downloads disabled leaves small pointers. The first command below
selects just the model branch, with no Linux build history.

```sh
GIT_LFS_SKIP_SMUDGE=1 git clone --depth 1 --single-branch \
  --branch model-backup/2027-01-02 \
  https://github.com/ornab74/kernel-lens-private-new.git proof-archive
cd proof-archive
python3 -B restore.py --pointers
python3 -B restore.py "$HOME/.cache/proof-model"
python3 -B restore.py "$HOME/.cache/proof-model" --verify
```

`--pointers` checks the index without downloading weights. The restore
checks each piece, then re-reads the complete file before publishing it.
It never overwrites a file with different bytes. To request the main
inference setup alone append `--only q9.gguf llama.tar.gz` to the restore
command. Allow about 16 GiB of disk space for both models and the Git LFS
cache. LFS downloads use the repository owner's GitHub LFS bandwidth.

## Restore from upstream

For routine use, save GitHub LFS bandwidth by using the pinned upstream
releases. From this directory on either branch run the following.
The identical digest checks apply. This route needs `curl` and about
8 GiB of disk space.

```sh
python3 -B restore.py "$HOME/.cache/proof-model" --upstream
```

To start the 9B inference service use the main branch checkout in
`binary-first/natural` and run `python3 -B model.py serve "$HOME/.cache/proof-model"`.
The 4B model served the earlier experiments described in the
[development notes](https://github.com/ornab74/kernel-lens-private-new/tree/main/binary-first/natural/development).
The saved-answer verification tools require neither language model.

## Attribution

The Qwen team published the [4B source model](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507)
and the [9B source model](https://huggingface.co/Qwen/Qwen3.5-9B).
Unsloth distributed the quantized versions. Each lists Apache 2.0.
The exact upstream license files are [4B](LICENSE-Qwen3-4B) and
[9B](LICENSE-Qwen3.5-9B). The bundled llama.cpp release carries
[the ggml authors' MIT license](LICENSE-llama.cpp). These third-party
works retain their respective licenses.
