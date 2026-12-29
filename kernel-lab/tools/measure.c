// SPDX-License-Identifier: GPL-2.0-only
/* Paired, self-contained Linux object files on a local binary pipe. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef int (*cmp_fn)(const void *, const void *, const void *);
typedef void (*swap_fn)(void *, void *, int, const void *);
typedef void (*kernel_sort)(void *, size_t, size_t, cmp_fn, swap_fn, const void *);
extern void ref_sort_r(void *, size_t, size_t, cmp_fn, swap_fn, const void *);
extern void next_sort_r(void *, size_t, size_t, cmp_fn, swap_fn, const void *);
#define LIMIT 4096

struct pair {
	uint32_t key;
	uint32_t id;
};

static int compare(const void *a, const void *b, const void *data)
{
	const struct pair *x = a, *y = b;
	uint64_t *count = (uint64_t *)data;

	++*count;
	return (x->key > y->key) - (x->key < y->key);
}

static int independent(const void *a, const void *b)
{
	const uint32_t *x = a, *y = b;

	return *x < *y ? -1 : *x > *y;
}

int main(void)
{
	static const kernel_sort variants[] = {ref_sort_r, next_sort_r};
	static uint32_t raw[LIMIT], reference[LIMIT];
	static struct pair items[LIMIT];
	static unsigned char used[LIMIT];
	uint32_t header[2];

	while (fread(header, sizeof(uint32_t), 2, stdin) == 2) {
		uint32_t mode = header[0], n = header[1];
		uint64_t calls = 0;

		if (mode > 1 || n > LIMIT || n < 32 ||
		    fread(raw, sizeof(*raw), n, stdin) != n)
			return 2;
		for (uint32_t i = 0; i < n; ++i) {
			items[i] = (struct pair){raw[i], i};
			reference[i] = raw[i];
			used[i] = 0;
		}
		qsort(reference, n, sizeof(*reference), independent);
		variants[mode](items, n, sizeof(*items), compare, NULL, &calls);
		for (uint32_t i = 0; i < n; ++i) {
			uint32_t id = items[i].id;

			if (items[i].key != reference[i] || id >= n || used[id] ||
			    raw[id] != items[i].key)
				return 3;
			used[id] = 1;
		}
		if (fwrite(&calls, sizeof(calls), 1, stdout) != 1 || fflush(stdout))
			return 4;
	}
	return ferror(stdin) ? 5 : 0;
}
