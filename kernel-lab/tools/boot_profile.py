# SPDX-License-Identifier: GPL-2.0-only
"""Temporary aggregate counters for the single-vCPU guest. No arguments or data are logged."""

from pathlib import Path
import sys

header = r"""#include <linux/init.h>
#include <linux/printk.h>

/* Test-only single-vCPU guest. Stop before the KUnit test workload. */
static bool tracking = true;
static unsigned long boot_arrays, boot_keys, boot_comps, boot_exchanges;
static unsigned long boot_default, boot_custom, boot_large, boot_accepted;

static int __init report_sort_usage(void)
{
	tracking = false;
	pr_info("SORTBOOT arrays=%lu keys=%lu default=%lu custom=%lu eligible=%lu accepted=%lu comparisons=%lu swaps=%lu\n",
		boot_arrays, boot_keys, boot_default, boot_custom, boot_large,
		boot_accepted, boot_comps, boot_exchanges);
	return 0;
}
late_initcall_sync(report_sort_usage);

"""


def once(s, old, new):
    if s.count(old) != 1:
        raise ValueError("profile injection site mismatch")
    return s.replace(old, new)


def instrument(variant):
    if variant not in ("original", "adaptive"):
        raise ValueError("unsupported profile")
    src = Path(__file__).resolve().parents[1] / "src" / (variant + ".c")
    s = src.read_text()
    s = once(s, "#include <linux/sort.h>\n", "#include <linux/sort.h>\n" + header)
    s = once(
        s,
        "\n\tif (swap_func == SWAP_WRAPPER) {",
        "\n\tif (tracking)\n\t\tboot_exchanges++;\n\tif (swap_func == SWAP_WRAPPER) {",
    )
    s = once(
        s,
        "\n\tif (cmp == _CMP_WRAPPER)",
        "\n\tif (tracking)\n\t\tboot_comps++;\n\tif (cmp == _CMP_WRAPPER)",
    )
    s = once(
        s,
        "\n\tif (!swap_func) {",
        r"""
	if (tracking) {
		boot_arrays++;
		boot_keys += num;
		if (!swap_func) {
			boot_default++;
			if (num >= 32)
				boot_large++;
		} else {
			boot_custom++;
		}
	}
	if (!swap_func) {""",
    )
    if variant == "adaptive":
        call = "if (num >= 32 && sort_one_run(base, n, size, cmp_func, swap_func, priv))"
        s = once(
            s,
            call + "\n\t\t\treturn;",
            call + " {\n\t\t\tif (tracking)\n\t\t\t\tboot_accepted++;\n\t\t\treturn;\n\t\t}",
        )
    return s


if __name__ == "__main__":
    print(instrument(sys.argv[1]), end="")
