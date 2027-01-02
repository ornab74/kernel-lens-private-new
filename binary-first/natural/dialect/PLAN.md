# Two observed language mismatches

The first responses on scheduling and connected components used
`for i = 0 to n-1`. The worker scheduler also requested a zero-filled
array. These are *observed development examples*. The raw primary
response on each remains a format failure, regardless of what happens
here. We chose the two requests because of the syntax in their first
answers. Both translated proposals matched the two original visible
examples during development. We have not run any additional input on
either translation at the time of this registration.

The [translator](translate.py) has no names or examples of applications.
It recognizes a complete answer with one or more inclusive counted
loops, supports `downto`, and normalizes word operators, comments and
simple assignment shorthand. It snapshots the bounds once, forbids
assigning to an active index and explicitly advances on `continue`.
A loop that reaches an endpoint stops before the counter can wrap.
A top-level `array of size n` is a capacity hint for an implicit zeroed
table. The requested size must fit the fixed table. The physical table
limits still apply, and this spelling does not introduce a separate
runtime bound of `n` on each access. No arbitrary expression is evaluated
by Python. Calls and array reads are unavailable in loop bounds.

## Rules

* Freeze the translated text and Linux digests from these two first
  responses before applying additional cases. Do not retry, hand-edit
  the translations or select another candidate on a failed check.
* Keep them outside the registered model, repair and session panels.
  Score the selected candidates on all original checks after the
  primary responses are finalized. Keep the failures as well.
* For successes recover labelled and structured C from each ELF, check
  both with GCC and TinyCC, replay their typed plans via the portable
  writer, and check the five implementations on all 4,096 fresh inputs
  per task in the [replication](../replication). Include them as
  separately named jobs in the additional [Linux boot check](../portable/EXTENDED.md).
* Apply the ordinary [24-round procedure](../study/TIMING.md) to all
  successful translations in a separate group. The model time belongs
  to the first counted-loop proposal. No claim about the general
  success rate or speed of translation is possible from two selected
  examples. The new dialect is optional for fresh batch requests.
