# The counter check and the line ending error

**Registered result**. The independent QEMU plugins agreed on all
212 intervals, including the 16 controls. All 1,696 deliberate
changes to copies of the two streams were detected. The registered
combined check failed in all 16 guests. The [unchanged results](evidence/results.json)
report zero complete agreements. They remain part of the release.

I introduced a parser mismatch in this diagnostic. The
[normal measurement reader](../unseen/records.py) loads the serial log
with `Path.read_text()`. The [diagnostic](markers.py) decoded the bytes
directly. Under Python's default text handling, a Windows-style CRLF
pair becomes a newline. Direct decoding leaves a carriage return at the
end of each captured check value. For example, the control check became
`"5715811\r"` and the reference was `"5715811"`. The initial development
test compared counters without testing this combined check.

**Post-hoc analysis**. The [replay](line_endings.py) reads each original
archive both ways. It requires the original failure, exact agreement of
the two counter streams, one extra terminal carriage return on each of
228 contract values and equality of every other parsed field. The normal
reader matches the reference exactly in all 16 guests. The [record](results/line-endings.json)
contains individual input digests and both counts. This is a second
analysis of the same attempts. The evidence files remain byte-identical.

Run `python3 -B -m hyperscale.measurement.line_endings --verify`. This
explains the diagnostic's contract failures. It cannot explain the
two invalid control intervals from the [first study](../unseen/ATTEMPTS.md).
