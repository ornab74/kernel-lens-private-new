// SPDX-License-Identifier: GPL-2.0-only
/* Userspace harness for the actual, self-contained Kbuild objects. */
#define _POSIX_C_SOURCE 200809L
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

typedef int (*cmp_fn)(const void *, const void *);
typedef void (*swap_fn)(void *, void *, int);
typedef void (*sort_fn)(void *, size_t, size_t, cmp_fn, swap_fn);
#define BUILD(x) extern void x##_sort(void *, size_t, size_t, cmp_fn, swap_fn);
#include "builds.h"
#undef BUILD
#define BUILD(x) {#x, x##_sort},
static const struct {
	const char *name;
	sort_fn sort;
} builds[] = {
#include "builds.h"
};
#undef BUILD
#define COUNT(a) (sizeof(a) / sizeof(*(a)))
#define MAX_N 8192
#define ROUNDS 21

static uint32_t input[MAX_N], reference[MAX_N], output[MAX_N+2];
static uint64_t state = UINT64_C(0x51d39eae9873a2e1);
static size_t checked;

static uint32_t sample(void)
{
	state ^= state << 13;
	state ^= state >> 7;
	state ^= state << 17;
	return state >> 32;
}

static int compare(const void *va, const void *vb)
{
	uint32_t a = *(const uint32_t *)va;
	uint32_t b = *(const uint32_t *)vb;

	return (a > b) - (a < b);
}

static void verify(unsigned int n)
{
	memcpy(reference, input, n * sizeof(*input));
	qsort(reference, n, sizeof(*input), compare);
	for (unsigned int b = 0; b < COUNT(builds); ++b) {
		output[0] = 0x154679db;
		output[n + 1] = 0xfbd98743;
		memcpy(output + 1, input, n * sizeof(*input));
		builds[b].sort(output + 1, n, sizeof(*input), compare, NULL);
		if (output[0] != 0x154679db || output[n+1] != 0xfbd98743 ||
		    memcmp(output + 1, reference, n * sizeof(*input))) {
			fprintf(stderr, "Failed comparison at %s, case %zu, n=%u\n",
				builds[b].name, checked, n);
			exit(1);
		}
	}
	++checked;
}

static void check_inputs(void)
{
	/* All ternary arrays up through eight keys. */
	for (unsigned int n = 0, limit = 1; n <= 8; ++n, limit *= 3) {
		for (unsigned int v = 0; v < limit; ++v) {
			unsigned int w = v;

			for (unsigned int i = 0; i < n; ++i, w /= 3)
				input[i] = w % 3;
			verify(n);
		}
	}
	/* All choices of one adjacent inversion at each length. */
	unsigned int lengths[] = {31, 32, 33, 47, 64, 127, 256, 1024};
	for (unsigned int s = 0; s < COUNT(lengths); ++s) {
		unsigned int n = lengths[s];

		for (unsigned int j = 1; j < n; ++j) {
			for (unsigned int i = 0; i < n; ++i)
				input[i] = i;
			input[j - 1] = j;
			input[j] = j - 1;
			verify(n);
		}
	}
	for (unsigned int j = 0; j < 3200; ++j) {
		unsigned int n = j < 2048 ? j : 32 + sample() % (MAX_N - 31);
		unsigned int span = 1 + sample() % 24;

		for (unsigned int i = 0; i < n; ++i) {
			uint32_t x = sample();
			switch (j % 8) {
			case 0: input[i] = x; break;
			case 1: input[i] = i / span; break;
			case 2: input[i] = (n - i) / span; break;
			case 3: input[i] = x % span; break;
			case 4: input[i] = (i & 1) ? 0 : UINT32_MAX; break;
			case 5: input[i] = i == n/3 ? 0 : i; break;
			case 6: input[i] = 0; break;
			default: input[i] = (n - i) ^ 3; break;
			}
		}
		verify(n);
	}
}

static uint64_t now(void)
{
	struct timespec t;

	if (clock_gettime(CLOCK_THREAD_CPUTIME_ID, &t))
		exit(2);
	return (uint64_t)t.tv_sec * 1000000000 + t.tv_nsec;
}

static const char *const patterns[] = {
	"ordered", "reversed", "constant", "random", "eight keys",
	"middle displaced", "late pair", "ordered ties", "random blocks"
};

static void prepare(unsigned int p, unsigned int n)
{
	for (unsigned int i = 0; i < n; ++i) {
		uint32_t x = i + 0x85ebca6bU + n * 119U;

		x ^= x >> 16;
		x *= 0x7feb352dU;
		x ^= x >> 15;
		x *= 0x846ca68bU;
		x ^= x >> 16;
		switch (p) {
		case 0: input[i] = i; break;
		case 1: input[i] = n - i; break;
		case 2: input[i] = 17; break;
		case 3: input[i] = x; break;
		case 4: input[i] = x & 7; break;
		case 5: input[i] = i == n/2 ? 0 : i + 1; break;
		case 6: input[i] = i; break;
		case 7: input[i] = i/7; break;
		default: input[i] = (i & ~31U) | (x & 31); break;
		}
	}
	if (p == 6) {
		input[n-3] = n-2;
		input[n-2] = n-3;
	}
}

static void bench(void)
{
	const unsigned int sizes[] = {32, 256, 4096};
	const unsigned int reps[] = {4000, 350, 16};

	puts("n,pattern,round,position,build,reps,ns_per_sort");
	for (unsigned int s = 0; s < COUNT(sizes); ++s) {
		unsigned int n = sizes[s];

		for (unsigned int p = 0; p < COUNT(patterns); ++p) {
			prepare(p, n);
			verify(n);
			for (unsigned int r = 0; r <= ROUNDS; ++r) {
				/* Rotate and alternate the execution order. Round zero warms up. */
				for (unsigned int k = 0; k < COUNT(builds); ++k) {
					unsigned int j = (r/2 + ((r & 1) ? k : COUNT(builds)-1-k)) % COUNT(builds);
					sort_fn f = builds[j].sort;
					uint64_t start = now();

					for (unsigned int t = 0; t < reps[s]; ++t) {
						memcpy(output, input, n * sizeof(*input));
						f(output, n, sizeof(*input), compare, NULL);
					}
					uint64_t delta = now() - start;

					if (memcmp(output, reference, n * sizeof(*input)))
						exit(3);
					if (r)
						printf("%u,%s,%u,%u,%s,%u,%.3f\n", n, patterns[p],
						       r, k, builds[j].name, reps[s], (double)delta/reps[s]);
				}
			}
		}
	}
}

int main(void)
{
	check_inputs();
	bench();
	fprintf(stderr, "%zu verified arrays per build, %zu builds, %zu total matches to libc qsort\n",
		checked, COUNT(builds), checked * COUNT(builds));
	return 0;
}
