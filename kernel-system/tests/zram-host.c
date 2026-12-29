// SPDX-License-Identifier: GPL-2.0-only
/* Time two isolated Linux page classifiers on a private copy of each input. */
#define _POSIX_C_SOURCE 200809L
#include <inttypes.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>

#define PAGE_SIZE 4096U
typedef unsigned long word;
_Static_assert(sizeof(word) == 8, "64-bit words required");
#include "zpages.h"

typedef bool (*classifier)(void *, word *);

static uint64_t thread_time(void)
{
	struct timespec t;

	if (clock_gettime(CLOCK_THREAD_CPUTIME_ID, &t))
		exit(2);
	return (uint64_t)t.tv_sec * UINT64_C(1000000000) + (uint64_t)t.tv_nsec;
}

struct sample {
	uint64_t ns;
	uint64_t uniform;
	uint64_t sum;
};

/* Keep one call site for both bodies and require every return value. */
static __attribute__((noipa)) struct sample
run(classifier f, unsigned char *data, unsigned pages, unsigned turns)
{
	struct sample s = {0};
	uint64_t start = thread_time();

	for (unsigned r = 0; r < turns; r++) {
		for (unsigned i = 0; i < pages; i++) {
			word result = 0;
			bool ok = f(data + (size_t)i * PAGE_SIZE, &result);

			s.uniform += ok;
			s.sum += result;
		}
	}
	s.ns = thread_time() - start;
	if (!s.ns)
		exit(3);
	return s;
}

int main(int argc, char **argv)
{
	if (argc != 4)
		return 4;
	unsigned pages = strtoul(argv[1], NULL, 10);
	unsigned count = strtoul(argv[2], NULL, 10);
	unsigned start = strtoul(argv[3], NULL, 10);
	if (!pages || pages > 32768 || !count || count > 64 || start > 1)
		return 5;
	unsigned char *data = aligned_alloc(PAGE_SIZE, (size_t)pages * PAGE_SIZE);
	if (!data || fread(data, PAGE_SIZE, pages, stdin) != pages ||
	    fgetc(stdin) != EOF || ferror(stdin))
		return 6;
	struct sample expected = run(original, data, pages, 1);
	unsigned turns = 1;
	while (run(original, data, pages, turns).ns < 8000000 && turns < (1U << 20))
		turns *= 2;
	const unsigned sequence[4][4] = {
		{0, 1, 2, 3}, {1, 0, 3, 2}, {2, 3, 1, 0}, {3, 2, 0, 1}
	};
	for (unsigned n = 0; n < count; n++) {
		struct sample v[4];
		/* Each run occupies each position, with both pair orders balanced. */
		unsigned first = (n + 2 * start) % 4;
		for (unsigned j = 0; j < 4; j++) {
			unsigned slot = sequence[first][j];
			classifier f = slot == 1 ? revised : original;

			run(f, data, pages, 1);
			v[slot] = run(f, data, pages, turns);
			if (v[slot].uniform != expected.uniform * turns ||
			    v[slot].sum != expected.sum * turns)
				return 7;
		}
		printf("%u %u %u %" PRIu64 " %" PRIu64, n, first, turns,
		       expected.uniform, expected.sum);
		for (unsigned i = 0; i < 4; i++)
			printf(" %" PRIu64, v[i].ns);
		putchar('\n');
	}
	free(data);
	return 0;
}
