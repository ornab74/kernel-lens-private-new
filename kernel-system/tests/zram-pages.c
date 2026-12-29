// SPDX-License-Identifier: GPL-2.0-only
/* The runner extracts both functions from verified kernel sources. */
#include <stdbool.h>
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <stdlib.h>

typedef WORD word;
#include "zpages.h"

static word data[PAGE_SIZE / sizeof(word)];
static unsigned long count;

static int check(int expected)
{
	word pa = 3, pb = 3;
	bool a = original(data, &pa);
	bool b = revised(data, &pb);

	count++;
	if (a != b || a != expected || pa != pb ||
	    pa != (expected ? data[0] : 3)) {
		fprintf(stderr, "mismatch at %lu\n", count);
		return 1;
	}
	return 0;
}

int main(void)
{
	const size_t n = sizeof(data) / sizeof(*data);
	const word values[] = {
		0, 1, ~(word)0, (word)0x0adc037d356c833fULL,
		(word)1 << (sizeof(word) * 8 - 1)
	};

	for (size_t i = 0; i < sizeof(values) / sizeof(*values); i++) {
		for (size_t j = 0; j < n; j++)
			data[j] = values[i];
		if (check(1))
			return 1;
		for (size_t j = 0; j < n; j++) {
			word value = (word)1 << (j % (sizeof(word) * 8));

			data[j] ^= value;
			if (check(0))
				return 1;
			data[j] ^= value;
		}
		/* Both ends agree and at least one interior word differs. */
		data[0] = data[n - 1] = ~values[i];
		if (check(0))
			return 1;
	}
	for (size_t i = 0; i < 1000; i++) {
		/* Also cover independent runs, paired differences and the tail. */
		memset(data, i & 255, sizeof(data));
		data[1 + (i * 333U) % (n - 2)] ^= 0x80;
		data[n - 2 - (i * 63U) % (n - 2)] ^= 0x20;
		if (check(0))
			return 1;
	}
	printf("%lu\n", count);
	return 0;
}
