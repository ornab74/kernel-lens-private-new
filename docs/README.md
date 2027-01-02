# Research notes

For the new Linux applications and socket filters, open the
[offline prompt studio](../binary-first/apps/Studio.html), read
[the measurements](../binary-first/apps/RESULTS.md) or
[replay the experiments](../binary-first/apps/REPRODUCE.md).

The [interactive progress report](Progress.html) covers earlier work. Download
the raw HTML file and open it locally to compare the [binary writer](../binary-first/INNOVATIONS.md)
and [Linux experiments](../hyperscale/WORKLOAD_RESULTS.md). The page
includes its own charts and the desktop screenshot.

To verify it against the saved experiment tables, run
`python3 -B docs/progress.py --verify` from the repository root.
For a check of all 90 combinations of screen size and selections,
add `--browser` with Playwright and Chromium installed.

## Earlier work

These documents follow the project from its first queue model to the decision to verify answers individually. Open the HTML files locally to try the interactive examples.

| Topic | Paper | Interactive example |
|---|---|---|
| Keeping up with a queue | [Continuous triage](pdf/continuous-triage.pdf) | [Text version](continuous-triage.txt) |
| Choosing the observation with the highest value | [Reverse inference](pdf/reverse-inference.pdf) | [Try the model](reverse-inference.html) |
| Sharing evidence | [Learning the evidence map](pdf/learning-the-evidence-map.pdf) | [Compare cases](which-cases-share-evidence.html) |
| Choosing what to run | [Choosing the next test](pdf/choosing-the-next-test.pdf) | [Test budget](invoice-test-budget.html) and [branches](one-test-many-branches.html) |
| Constructing an input | [Generating a regression test](pdf/generating-a-regression-test.pdf) | [Generate a total](generate-invoice-total.html) |
| Defining the expected result | [Learning an oracle](pdf/learning-a-regression-oracle.pdf) | [Teach the oracle](teach-invoice-oracle.html) |
| Inferring intent | [Learning from repairs](pdf/learning-intent-from-repairs.pdf) | [Repair history](learning-from-repairs.html) |
| Checking confidence | [When confidence is wrong](pdf/when-confidence-is-wrong.pdf) | [Challenge an estimate](challenging-confidence.html) |
| Limiting an answer's scope | [How far can one answer travel?](pdf/how-far-can-one-answer-travel.pdf) | [Compare answer scope](when-answers-transfer.html) |

[Project map and runnable labs](../README.md) · [Kernel experiment](../kernel-system/README.md)
