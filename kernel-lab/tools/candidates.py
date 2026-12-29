"""Generate three initial alternatives and ordinary source patches."""

from pathlib import Path
from difflib import unified_diff

root = Path(__file__).resolve().parents[1]
old = (root / "src/original.c").read_text()
hook = " * Loop invariants:\n"
assert old.count(hook) == 1
where = old.index("\n\t}", old.index("swap_func = SWAP_BYTES;"))
helper = old.index("/**\n * sort_r -")
asc = r"""static bool already_ordered(const void *base, size_t n, size_t size,
			    cmp_r_func_t cmp, const void *priv)
{
	size_t pos;

	for (pos = size; pos < n; pos += size)
		if (do_cmp(base + pos - size, base + pos, cmp, priv) > 0)
			return false;
	return true;
}

"""
mono = r"""/*
 * Test the two ends first so that a misplaced tail can reject the
 * shortcut cheaply. Every adjacent pair must agree before any write.
 * Equal endpoints select ascending order, including constant arrays.
 */
static bool sort_monotone(void *base, size_t n, size_t size, cmp_r_func_t cmp,
			  swap_r_func_t swap_fn, const void *priv)
{
	size_t left, right = n - size;
	bool reverse = do_cmp(base, base + right, cmp, priv) > 0;
	int order;

	order = do_cmp(base + right - size, base + right, cmp, priv);
	if (reverse ? order < 0 : order > 0)
		return false;

	for (left = size; left < right; left += size) {
		order = do_cmp(base + left - size, base + left, cmp, priv);
		if (reverse ? order < 0 : order > 0)
			return false;
	}

	if (reverse)
		for (left = 0; left < right; left += size, right -= size)
			do_swap(base + left, base + right, size, swap_fn, priv);
	return true;
}

"""
guarded = (
    mono.replace(
        "for (left = size; left < right; left += size) {",
        """/* Probe the middle before scanning a long initial run. */
	left = (n / size / 2) * size;
	order = do_cmp(base + left - size, base + left, cmp, priv);
	if (reverse ? order < 0 : order > 0)
		return false;

	for (left = size; left < right; left += size) {""",
    )
    .replace(
        "size_t n, size_t size, cmp_r_func_t cmp,",
        "size_t n, size_t num, size_t size,\n\t\t\t  cmp_r_func_t cmp,",
    )
    .replace("n / size / 2", "num / 2")
)
for name, fn, call in [
    ("ascending", asc, "already_ordered(base, n, size, cmp_func, priv)"),
    ("guarded", guarded, "sort_monotone(base, n, num, size, cmp_func, swap_func, priv)"),
    ("monotone", mono, "sort_monotone(base, n, size, cmp_func, swap_func, priv)"),
]:
    extra = (
        "\n\n\t\t/* Keep the original path for small arrays and custom swaps. */\n\t\tif (num >= 32 && "
        + call
        + ")\n\t\t\treturn;"
    )
    source = old[:helper] + fn + old[helper:where] + extra + old[where:]
    source = source.replace(
        " * This performs n*log2", " * The heapsort fallback performs n*log2"
    ).replace(
        " * This function does a heapsort on the given array.",
        " * Large arrays using the default swap first get a linear check for\n * "
        + ("sorted" if name == "ascending" else "monotone")
        + " input. Other inputs use heapsort.",
    )
    (root / "src" / (name + ".c")).write_text(source)
    delta = unified_diff(
        old.splitlines(True), source.splitlines(True), "a/lib/sort.c", "b/lib/sort.c"
    )
    (root / "patches" / (name + ".patch")).write_text("".join(delta))
