// SPDX-License-Identifier: GPL-2.0-only
/* Dedicated to this lab's isolated Linux guest. Only /dev/zram0 is writable.
 * Prepare all memory first. Count direct transfers, not file generation,
 * allocation, mounting, printing or verification.
 */
#define _GNU_SOURCE
#include <fcntl.h>
#include <linux/fs.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

enum { PAGE = 4096, STEP = 65536 };

__attribute__((noinline, noipa, section(".work_marker")))
void boundary(void)
{
	asm volatile("nop" : : : "memory");
}

static uint64_t mono(void)
{
	struct timespec t;

	if (clock_gettime(CLOCK_MONOTONIC, &t))
		abort();
	return t.tv_sec * 1000000000ULL + t.tv_nsec;
}

static int transfer(int fd, void *buffer, size_t bytes, int write_mode)
{
	unsigned char *data = buffer;
	uint64_t start = mono();

	boundary();
	for (size_t off = 0; off < bytes; off += STEP) {
		size_t n = bytes - off < STEP ? bytes - off : STEP;
		ssize_t actual = write_mode ? pwrite(fd, data + off, n, off) :
					      pread(fd, data + off, n, off);

		if (actual != (ssize_t)n)
			return 1;
	}
	boundary();
	uint64_t elapsed = mono() - start;

	printf("Z_INTERVAL %s %zu %llu\n", write_mode ? "write" : "read",
	       bytes, (unsigned long long)elapsed);
	return 0;
}

int main(int argc, char **argv)
{
	int input, dev;
	struct stat file;
	void *contents = NULL, *result = NULL;
	uint64_t size = 0;

	if (argc != 2 || sysconf(_SC_PAGESIZE) != PAGE)
		return 2;
	input = open(argv[1], O_RDONLY);
	if (input < 0 || fstat(input, &file) || !S_ISREG(file.st_mode) ||
	    file.st_size <= 0 || file.st_size > 32 * 1024 * 1024 ||
	    file.st_size % PAGE)
		return 3;
	size_t bytes = file.st_size;

	if (posix_memalign(&contents, PAGE, bytes) || posix_memalign(&result, PAGE, bytes))
		return 4;
	if (read(input, contents, bytes) != (ssize_t)bytes || close(input))
		return 5;
	memset(result, 123, bytes);
	dev = open("/dev/zram0", O_RDWR | O_DIRECT | O_EXCL);
	if (dev < 0 || ioctl(dev, BLKGETSIZE64, &size) || size != bytes)
		return 6;
	if (transfer(dev, contents, bytes, 1) || transfer(dev, result, bytes, 0))
		return 7;
	if (memcmp(contents, result, bytes) || close(dev))
		return 8;
	free(contents);
	free(result);
	printf("Z_READBACK %zu\n", bytes);
	return 0;
}
