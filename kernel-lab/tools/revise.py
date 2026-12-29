# SPDX-License-Identifier: GPL-2.0-only
"""Follow-up source revision prompted by measured late-inversion overhead."""

from pathlib import Path
from difflib import unified_diff

root = Path(__file__).resolve().parents[1]
original = (root / "src/original.c").read_text()
first = (root / "src/monotone.c").read_text()
helper = r"""/* Is the adjacent order wrong in the proposed direction? */
static bool out_of_order(void *a, void *b, bool reverse,
			 cmp_r_func_t cmp, const void *priv)
{
	return reverse ? do_cmp(b, a, cmp, priv) > 0 :
			 do_cmp(a, b, cmp, priv) > 0;
}

/*
 * For a linear check to succeed, either the entire array is monotone
 * or removing one element leaves it monotone. Choose a direction using
 * two interior keys. A poor guess can only cause a fallback to heapsort.
 *
 * At the first inversion choose one of its two keys. If skipping the
 * left key breaks the prefix, skip the right key instead. Check the
 * remaining sequence before doing any writes. A single insertion then
 * suffices. A reverse run is flipped at the end. This takes constant
 * extra storage and O(num) comparisons, including on failure.
 */
static bool sort_one_run(void *base, size_t n, size_t size, cmp_r_func_t cmp,
			 swap_r_func_t swap_fn, const void *priv)
{
	size_t i, j, prev, last = n - size;
	bool reverse, low;

	reverse = do_cmp(base + size, base + last - size, cmp, priv) > 0;
	for (i = size; i < n; i += size)
		if (out_of_order(base + i - size, base + i, reverse, cmp, priv))
			break;

	if (i < n) {
		low = i > size && out_of_order(base + i - 2 * size, base + i,
					       reverse, cmp, priv);
		prev = low ? i - size : i;
		for (j = i + size; j < n; j += size) {
			if (out_of_order(base + prev, base + j, reverse, cmp, priv))
				return false;
			prev = j;
		}

		/* The other keys are in order. Move just the selected key. */
		for (j = i; j && j < n; j = low ? j - size : j + size) {
			if (!out_of_order(base + j - size, base + j, reverse,
					  cmp, priv))
				break;
			do_swap(base + j - size, base + j, size, swap_fn, priv);
		}
	}

	if (reverse)
		for (i = 0; i < last; i += size, last -= size)
			do_swap(base + i, base + last, size, swap_fn, priv);
	return true;
}

"""
source = (
    first[: first.index("/*\n * Test the two ends")]
    + helper
    + first[first.index("/**\n * sort_r -") :]
)
source = source.replace("sort_monotone(", "sort_one_run(").replace(
    " * monotone input. Other inputs use heapsort.  You may provide",
    " * a run with at most one misplaced element. Otherwise we use heapsort.\n * You may provide",
)
source = source.replace(
    " * You may provide\n * a swap_func function if you need to do something more than a memory\n * copy (e.g. fix up pointers or auxiliary data), but the built-in swap\n * avoids a slow retpoline and so is significantly faster.",
    " * You may provide a swap_func if you need to do more than a memory\n * copy (e.g. fix up pointers or auxiliary data). The built-in swap\n * avoids a slow retpoline and so is significantly faster.",
)
(root / "src/adaptive.c").write_text(source)
(root / "patches/adaptive.patch").write_text(
    "".join(
        unified_diff(
            original.splitlines(True), source.splitlines(True), "a/lib/sort.c", "b/lib/sort.c"
        )
    )
)
