# Inspect an application offline

Open the released `Proof.html` in a recent browser with Web Crypto and
JavaScript enabled. The file has no external assets, makes no requests
and never starts a program. Choose an application and try either example
or your own short input. The preview uses a separate 64-bit interpreter
with a 16 KiB input limit and a one-million-action budget. A failed
preview on a large example can reflect a browser limit. On saved text
examples it uses the original bytes, including CRLF. Editing a text area
uses the browser's normalized line endings. Binary inputs use hexadecimal
pairs.

For an **Interactive** program, type a command and press Enter. Each
submission replays the history from the start and stops at the next
read. Use **Clear session** for a fresh process. The browser checks
the reply boundaries for the short examples in the offline audit.
Actual Linux checks use separate pipes and wait for each reply before
sending the next command. Browser rendering speed is outside all of
the benchmarks.

The page carries compact typed actions, learned intervals, a shared
primitive library, expected hashes, answers and recovered C. It has no
complete ELF files. [writer.js](writer.js) predicts the action bytes
and reconstructs the selected image in the browser. Only after the
ELF, typed plan and both complete C files have the expected digests does the page
enable downloads. Inspect the instructions, branch destinations and
C forms, or export the typed plan to the [portable writer](../portable).
Check the hash against an independently trusted checkout as well. A
digest stored alongside the data cannot establish the file's origin.

The **Model results** view contains the local model's saved answers,
errors and edit outcomes. The first and last raw columns show the
language model output before automatic edits. Open a row to examine
postprocessing separately. The version selector on a program page
distinguishes coding-assistant, local and edited answers. The download
uses the selected version. Plans ending in `.liv` use the [interactive
writer](../live/emit.c) and `.act` plans use the [batch writer](../portable/emit.c).
**Use a new prompt** shows commands for the separate Linux model
process. The offline viewer has no language model weights.

From `binary-first/natural` run these checks.

```sh
python3 -B -m viewer.bundle
python3 -B -m viewer.audit
python3 -B -m viewer.test_ui
```

The audit needs Node.js with BigInt and the built-in byte APIs. It
independently reproduces the ELF and C hashes and checks every short
success case. The last command uses Python Playwright and Chromium
with an intercepted test origin and network access disabled. It tests
browser downloads, controls, mobile layouts, the model records and the
behavior on a changed digest. To render an assistant-only development
snapshot give the first command `--demo --create --output new.html` and
the others `--demo`.
