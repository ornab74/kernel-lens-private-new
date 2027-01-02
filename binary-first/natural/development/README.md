# What went wrong during development

These are **development prompts**. They were used to choose a guide and
a serving configuration. They do not enter the scored study. The three
requests concern a numerical summary, chat room totals and balanced
parentheses. Their complete wordings are in the JSON files. The 4, 3
and 3 checks are in [pilot.py](pilot.py). A task passes only if all
its tests pass. Run `python3 -B -m development.audit` from the parent
directory to replay the [observations](results.json).

| Saved answers | Model | Manual | Conditions | Tasks fully passed |
|---|---|---|---|---:|
| `first` | 9B | 1 | Flat actions, greedy | 0/1 |
| `second` | 9B | 2 | Flat grammar | 0/1 |
| `third` | 9B | 3 | Blocks and grammar | 0/1 |
| `four1–3` | 4B | 3 | Blocks and grammar | 0/3 |
| `e1–3` | 4B | 4 | Nested expressions, grammar | 0/3 |
| `r1–3` | 4B | 4 | One retry of each `e` answer | 0/3 |
| `open1–3` | 4B | 4 | No grammar | 0/3 |
| `deep1–3` | 9B | 4 | No grammar, 512-token deliberation budget | 1/3 |
| `long1–3` | 9B | 5 | No grammar, 2,048-token deliberation budget | 2/3 |

The first three tries all used the same numerical task. The constrained
output grammar prevented some errors and still admitted many wrong
answers. The smaller model generated references to unassigned variables,
then produced parseable but wrong programs. More room for reasoning,
a revised manual and expanded expression handling coincided with an
improvement. Several variables changed together. We cannot attribute
the change to any one of them.

The [last channel report](long2.json) considered a tab-separated row
but used `stop` inside a loop at EOF. Its code to produce the report was
unreachable. It also failed to register later new channels and did not
check the validity of all integers. We added a general feedback diagnostic
for output operations disconnected from program entry before scoring.
We did not edit this program or rerun the pilot to give it credit.

The historical grammars and clients are in [history](history). The JSON
records store the final answer, payload hash, model timing and settings.
`local` designates [the pinned Qwen3.5-9B](../model.py). `qwen4` was
[Qwen3-4B-Instruct-2507 Q4_K_M](https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF/resolve/a06e946bb6b655725eafa393f4a9745d460374c9/Qwen3-4B-Instruct-2507-Q4_K_M.gguf)
with SHA-256 `3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597`.
The earlier programs were originally evaluated with the instruction
writer. This audit uses the byte-identical action writer. V5 uses the
[active manual](../guide.txt). The server ran all three `long` requests
concurrently, so their overlapping durations must not be summed as wall
time. No weights or private model deliberation are distributed here.
