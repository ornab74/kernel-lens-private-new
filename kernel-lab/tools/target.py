# SPDX-License-Identifier: GPL-2.0-only
"""Offer the learned optimization as an explicit, built-in-only sorting choice."""

from difflib import unified_diff
from pathlib import Path

root = Path(__file__).resolve().parents[1]
src = root / "src"
old = (src / "original.c").read_text()
header = (src / "original-sort.h").read_text()
rev = (src / "adaptive.c").read_text()
helper = rev[rev.index("/* Is the adjacent order") : rev.index("/**\n * sort_r -")]
entry = r"""/*
 * Lab revision, 2026-12-24. Built-in callers can opt in for workloads
 * known to be nearly ordered. Ordinary sort() and sort_r() are unchanged.
 * A false hint affects cost only. Never depend on the order of tied keys.
 */
void sort_r_nearly_sorted(void *base, size_t num, size_t size,
			  cmp_r_func_t cmp_func, swap_r_func_t swap_func,
			  const void *priv)
{
	if (num >= 32 && size && !swap_func) {
		swap_r_func_t fn;

		if (is_aligned(base, size, 8))
			fn = SWAP_WORDS_64;
		else if (is_aligned(base, size, 4))
			fn = SWAP_WORDS_32;
		else
			fn = SWAP_BYTES;

		if (sort_one_run(base, num * size, size, cmp_func, fn, priv))
			return;
	}

	sort_r(base, num, size, cmp_func, swap_func, priv);
}

void sort_nearly_sorted(void *base, size_t num, size_t size,
			cmp_func_t cmp_func, swap_func_t swap_func)
{
	struct wrapper w = { .cmp = cmp_func, .swap = swap_func };

	sort_r_nearly_sorted(base, num, size, _CMP_WRAPPER,
			     swap_func ? SWAP_WRAPPER : NULL, &w);
}
"""
new = old + "\n" + helper + entry
newhead = header.replace(
    "#endif",
    r"""/* Lab revision, 2026-12-24. Optional when nearly ordered input is common. */
void sort_r_nearly_sorted(void *base, size_t num, size_t size,
			  cmp_r_func_t cmp_func, swap_r_func_t swap_func,
			  const void *priv);
void sort_nearly_sorted(void *base, size_t num, size_t size,
			cmp_func_t cmp_func, swap_func_t swap_func);

#endif""",
)


def delta(a, b, file):
    return "".join(
        unified_diff(
            a.splitlines(True),
            b.splitlines(True),
            "a/" + file if a else "/dev/null",
            "b/" + file,
        )
    )


(src / "targeted.c").write_text(new)
(src / "targeted-sort.h").write_text(newhead)
(root / "patches/targeted.patch").write_text(
    delta(old, new, "lib/sort.c") + delta(header, newhead, "include/linux/sort.h")
)
lab = (src / "sort_lab.c").read_text()
extra = (
    lab.replace("sort_r(", "sort_r_nearly_sorted(")
    .replace("\t\tsort(", "\t\tsort_nearly_sorted(")
    .replace("SORTLAB ", "SORTHINT ")
    .replace("matrix", "matrix_hint")
    .replace("odd_width", "odd_width_hint")
    .replace('"sort_evidence"', '"sort_hint_evidence"')
)
(src / "sort_lab_hint.c").write_text(extra)
testpatch = """--- a/lib/Makefile
+++ b/lib/Makefile
@@ -80,6 +80,7 @@
 obj-$(CONFIG_TEST_RHASHTABLE) += test_rhashtable.o
 obj-$(CONFIG_TEST_SORT) += test_sort.o
 obj-$(CONFIG_TEST_SORT) += sort_lab.o
+obj-$(CONFIG_TEST_SORT) += sort_lab_hint.o
 obj-$(CONFIG_TEST_STATIC_KEYS) += test_static_keys.o
 obj-$(CONFIG_TEST_STATIC_KEYS) += test_static_key_base.o
 obj-$(CONFIG_TEST_DYNAMIC_DEBUG) += test_dynamic_debug.o
"""
(root / "patches/target-tests.patch").write_text(
    testpatch + delta("", extra, "lib/sort_lab_hint.c")
)
