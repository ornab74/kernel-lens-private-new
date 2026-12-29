// SPDX-License-Identifier: GPL-2.0-only
/* Appended after source-derived conversion routines for the local CPU study.
 * One input row is one formatting request. No system calls in the inner loop.
 */
#include <stdlib.h>
#include <time.h>
#include <sys/resource.h>

struct field {
	uint64_t value;
	uint32_t width;
	char prefix[36];
};
_Static_assert(sizeof(struct field) == 48, "unexpected test record layout");

#define FIELDS 8192
static struct field fields[FIELDS];
static char data[FIELDS * 64];
typedef void (*printer)(struct seq_file *, const char *, unsigned long long,
			unsigned int);
static printer const code[] = { original, control, digits, pairwrite };
/* Four-period Williams square. The reverse order of function definitions is
 * compiled separately. Every version appears once in every position per cycle.
 */
static const unsigned int schedule[4][4] = {
	{0, 1, 3, 2}, {1, 2, 0, 3}, {2, 3, 1, 0}, {3, 0, 2, 1}
};

static uint64_t ns(void)
{
	struct timespec ts;

	assert(clock_gettime(CLOCK_THREAD_CPUTIME_ID, &ts) == 0);
	return (uint64_t)ts.tv_sec * 1000000000ULL + ts.tv_nsec;
}

static __attribute__((noinline, noclone)) size_t
exercise(printer print, size_t n, unsigned int times)
{
	struct seq_file m = { data, sizeof(data), 0 };

	while (times--) {
		m.count = 0;
		for (size_t i = 0; i < n; i++)
			print(&m, fields[i].prefix, fields[i].value, fields[i].width);
		asm volatile("" : : "r"(m.count), "r"(m.buf) : "memory");
	}
	return m.count;
}

int main(int argc, char **argv)
{
	assert(argc == 4);
	unsigned int block = strtoul(argv[1], NULL, 10);
	unsigned int calls = strtoul(argv[2], NULL, 10);
	unsigned int groups = strtoul(argv[3], NULL, 10);
	assert(block < 4 && groups > 0 && groups <= 32 && calls <= 8000000);
	size_t bytes = fread(fields, 1, sizeof(fields), stdin);
	size_t n = bytes / sizeof(*fields);

	assert(n && bytes == n * sizeof(*fields) && !ferror(stdin));
	assert(fgetc(stdin) == EOF && !ferror(stdin));
	for (size_t i = 0; i < n; i++)
		assert(fields[i].prefix[35] == 0 && fields[i].width <= 24);
	unsigned int times = (calls + n - 1) / n;
	assert(times);
	for (int k = 0; k < 4; k++) {
		size_t used = exercise(code[k], n, 32);
		assert(used > 0 && used < sizeof(data));
		assert(fwrite(data, 1, used, stdout) == used);
	}
	for (unsigned int b = 0; b < groups; b++) {
		for (int step = 0; step < 4; step++) {
			unsigned int k = schedule[(block + b) % 4][step];
			struct rusage pre, post;
			size_t used = exercise(code[k], n, 4096 / n + 1);
			assert(used && used < sizeof(data));
			assert(getrusage(RUSAGE_SELF, &pre) == 0);
			uint64_t start = ns();
			size_t complete = exercise(code[k], n, times);
			uint64_t end = ns();
			assert(getrusage(RUSAGE_SELF, &post) == 0);
			assert(end > start && complete == used);
			fprintf(stderr, "%u %d %u %zu %llu %ld %ld\n", b, step, k,
				n * times, (unsigned long long)(end - start),
				post.ru_nvcsw - pre.ru_nvcsw,
				post.ru_nivcsw - pre.ru_nivcsw);
			assert(fwrite(data, 1, complete, stdout) == complete);
		}
	}
	assert(fflush(stdout) == 0);
	return 0;
}
