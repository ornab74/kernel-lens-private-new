// SPDX-License-Identifier: GPL-2.0-only
/* Record-level oracle for the transition into the optional linear path. */
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef int (*cmp_fn)(const void *, const void *, const void *);
typedef void (*swap_fn)(void *, void *, int, const void *);
extern void sort_r(void *, size_t, size_t, cmp_fn, swap_fn, const void *);

#define MAX_N 129
#define MAX_W 24
#define SLOTS (32 + MAX_N * MAX_W)

static uint8_t src[SLOTS], buf[SLOTS], keys[MAX_N];
static size_t cases, custom_calls;
static int descending;

static int compare(const void *a, const void *b, const void *data)
{
	const uint8_t x = *(const uint8_t *)a, y = *(const uint8_t *)b;

	if (data != &descending)
		abort();
	if (x == y)
		return 0;
	return ((x < y) != descending) ? INT_MIN : INT_MAX;
}

static void custom_swap(void *a, void *b, int size, const void *data)
{
	uint8_t tmp[MAX_W];

	if (data != &descending || size < 1 || size > MAX_W)
		abort();
	++custom_calls;
	memcpy(tmp, a, size);
	memcpy(a, b, size);
	memcpy(b, tmp, size);
}

static void run(unsigned int n, unsigned int w, unsigned int offset, int custom)
{
	uint8_t *data = buf + 8 + offset;
	uint8_t seen[MAX_N] = {0};
	unsigned int counts[256] = {0};

	memset(buf, 0x93, sizeof(buf));
	for (unsigned int i = 0; i < n; ++i) {
		uint8_t *rec = data + i * w;

		++counts[keys[i]];
		rec[0] = keys[i];
		if (w > 1)
			rec[1] = i;
		for (unsigned int k = 2; k < w; ++k)
			rec[k] = (uint8_t)(23 * i + 11 * k);
	}
	memcpy(src, buf, sizeof(buf));
	sort_r(data, n, w, compare, custom ? custom_swap : NULL, &descending);
	for (unsigned int i = 0; i < n; ++i) {
		uint8_t *rec = data + i * w;
		unsigned int id = w > 1 ? rec[1] : 0;

		if (!counts[rec[0]]--)
			abort();
		if (i && (descending ? data[(i - 1) * w] < rec[0] :
				      data[(i - 1) * w] > rec[0]))
			abort();
		if (w > 1 && (id >= n || seen[id]++ ||
			      memcmp(rec, src + 8 + offset + id * w, w)))
			abort();
	}
	size_t end = 8 + offset + n * w;

	if (memcmp(src, buf, 8 + offset) || memcmp(src + end, buf + end, sizeof(buf) - end))
		abort();
	++cases;
}

int main(void)
{
	static const unsigned int lens[] = {31, 32, 33, 63, 64, 65, 127, 128, 129};
	static const unsigned int widths[] = {1, 2, 3, 4, 5, 7, 8, 12, 16, 24};

	for (descending = 0; descending < 2; ++descending) {
		for (unsigned int n = 31; n <= 33; ++n) {
			for (unsigned int block = 0; block < 3; ++block) {
				unsigned int at = block * (n - 8) / 2;

				for (unsigned int value = 0; value < 6561; ++value) {
					unsigned int v = value;

					for (unsigned int i = 0; i < n; ++i)
						keys[i] = i < at ? 0 : 2;
					for (unsigned int i = 0; i < 8; ++i, v /= 3)
						keys[at + i] = v % 3;
					run(n, 8, 0, 0);
				}
			}
		}
		for (unsigned int i = 0; i < sizeof(lens) / sizeof(lens[0]); ++i) {
			unsigned int n = lens[i];

			for (unsigned int j = 0; j < sizeof(widths) / sizeof(widths[0]); ++j)
				for (unsigned int offset = 0; offset < 8; ++offset)
					for (unsigned int pattern = 0; pattern < 6; ++pattern)
						for (int custom = 0; custom < 2; ++custom) {
							for (unsigned int k = 0; k < n; ++k) {
								switch (pattern) {
								case 0: keys[k] = k / 4; break;
								case 1: keys[k] = (n - k) / 3; break;
								case 2: keys[k] = k == n - 3 ? 0 : k; break;
								case 3: keys[k] = k == 0 ? n : k; break;
								case 4: keys[k] = (k * 47 + n) % 23; break;
								default: keys[k] = 5; break;
								}
							}
							run(n, widths[j], offset, custom);
						}
		}
	}
	if (!custom_calls)
		abort();
	printf("%zu arrays passed, %zu custom exchanges\n", cases, custom_calls);
	return 0;
}
