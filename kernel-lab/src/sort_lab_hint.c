// SPDX-License-Identifier: GPL-2.0-only
/* Deterministic, test-only evidence. No timing or allocation in the comparator. */
#include <kunit/test.h>
#include <linux/sort.h>
#include <linux/slab.h>

#define LAB_MAX 4096

struct item {
	u32 key;
	u32 id;
};

struct tally {
	u32 comparisons;
	u32 swaps;
	bool descending;
};

static u32 shape_key(unsigned int shape, u32 i, u32 n)
{
	u32 x = i + 0x85ebca6bU + n * 119U;

	x ^= x >> 16;
	x *= 0x7feb352dU;
	x ^= x >> 15;
	x *= 0x846ca68bU;
	x ^= x >> 16;

	switch (shape) {
	case 0: return i;
	case 1: return n - i;
	case 2: return 17;
	case 3: return i / 7;
	case 4: return x;
	case 5: return x & 7;
	case 6: return i == 0 ? n : i;
	case 7: return i == n - 1 ? 0 : i + 1;
	case 8: return i == n / 2 ? 0 : i + 1;
	case 9: return i & 1 ? n - i / 2 : i / 2;
	case 10: return (i + n / 3) % n;
	case 11: return min(i, n - i);
	case 12: return (n - i) / 7;
	case 13: return i % 19 == 18 ? i - 3 : i;
	case 14: return i == n / 4 ? 0 : i + 1;
	default: return i % 3 ? i : x;
	}
}

static int count_cmp(const void *a, const void *b, const void *ctx)
{
	const struct item *x = a, *y = b;
	struct tally *t = (struct tally *)ctx;
	int sign = (x->key > y->key) - (x->key < y->key);

	t->comparisons++;
	return t->descending ? -sign : sign;
}

static void count_swap(void *a, void *b, int size, const void *ctx)
{
	struct tally *t = (struct tally *)ctx;

	t->swaps++;
	swap(*(struct item *)a, *(struct item *)b);
}

static void matrix_hint(struct kunit *test)
{
	static const u16 sizes[] = {
		0, 1, 2, 3, 7, 15, 16, 17, 31, 32, 33, 47, 63, 64, 65, 95,
		127, 128, 129, 191, 255, 256, 257, 383, 511, 512, 513,
		767, 1023, 1024, 1025, 1536, 2047, 2048, 2049, 3072, 4096,
	};
	unsigned int h, j, mode, i;
	struct item *v;
	u8 *seen;

	v = kunit_kmalloc_array(test, LAB_MAX, sizeof(*v), GFP_KERNEL);
	seen = kunit_kmalloc(test, LAB_MAX, GFP_KERNEL);
	KUNIT_ASSERT_NOT_NULL(test, v);
	KUNIT_ASSERT_NOT_NULL(test, seen);
	for (h = 0; h < 16; h++) {
		for (j = 0; j < ARRAY_SIZE(sizes); j++) {
			unsigned int n = sizes[j];
			struct tally t[3] = { };

			for (mode = 0; mode < 3; mode++) {
				t[mode].descending = mode == 1;
				memset(seen, 0, n);
				for (i = 0; i < n; i++) {
					v[i].key = shape_key(h, i, n);
					v[i].id = i;
				}
				sort_r_nearly_sorted(v, n, sizeof(*v), count_cmp,
				       mode == 2 ? count_swap : NULL, &t[mode]);
				for (i = 0; i < n; i++) {
					u32 id = v[i].id;

					if (id >= n || seen[id] ||
					    v[i].key != shape_key(h, id, n) ||
					    (i && (mode == 1 ?
						   v[i - 1].key < v[i].key :
						   v[i - 1].key > v[i].key))) {
						KUNIT_FAIL(test, "shape=%u n=%u mode=%u i=%u",
							   h, n, mode, i);
						return;
					}
					seen[id] = 1;
				}
			}
			pr_info("SORTHINT %u %u %u %u %u %u\n", h, n,
				t[0].comparisons, t[1].comparisons,
				t[2].comparisons, t[2].swaps);
			cond_resched();
		}
	}
}

static int cmp24(const void *a, const void *b)
{
	return memcmp(a, b, 3);
}

static void odd_width_hint(struct kunit *test)
{
	u8 data[3 * 67 + 2];
	unsigned int i, run;

	/* Byte-wide fallback, unaligned start, two guard bytes. */
	for (run = 0; run < 3; run++) {
		data[0] = 123;
		data[sizeof(data) - 1] = 231;
		for (i = 0; i < 67; i++) {
			u8 id = run == 0 ? i : run == 1 ? 66 - i : i * 13 % 67;

			data[1 + 3*i] = id;
			data[2 + 3*i] = id ^ 0x5a;
			data[3 + 3*i] = 66 - id;
		}
		sort_nearly_sorted(data + 1, 67, 3, cmp24, NULL);
		for (i = 0; i < 67; i++) {
			KUNIT_ASSERT_EQ(test, data[1 + 3*i], i);
			KUNIT_ASSERT_EQ(test, data[2 + 3*i], i ^ 0x5a);
			KUNIT_ASSERT_EQ(test, data[3 + 3*i], 66 - i);
		}
		KUNIT_ASSERT_EQ(test, data[0], 123);
		KUNIT_ASSERT_EQ(test, data[sizeof(data) - 1], 231);
	}
}

static struct kunit_case cases[] = {
	KUNIT_CASE(matrix_hint),
	KUNIT_CASE(odd_width_hint),
	{}
};

static struct kunit_suite suite = {
	.name = "sort_hint_evidence",
	.test_cases = cases,
};
kunit_test_suite(suite);
