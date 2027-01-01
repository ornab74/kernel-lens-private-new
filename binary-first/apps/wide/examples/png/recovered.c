/* Recovered from 244b3915282b89ccb4dfa28b4366cff006ca95c91786cdb1ec2380d2014742d7. */
#define GRAY 1
#define INVERT 0
#define MIRROR 1
#define FLIP 0
#define LARGE_IO 1
#define _GNU_SOURCE
#include <errno.h>
#include <linux/audit.h>
#include <linux/filter.h>
#include <linux/seccomp.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/syscall.h>
#include <unistd.h>

enum { BLOCK = LARGE_IO ? 65536 : 4096 };
static unsigned char output[BLOCK];
static size_t pending;

static void restrict_worker(void)
{
    struct sock_filter instructions[] = {
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, 4),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, AUDIT_ARCH_X86_64, 1, 0),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_KILL_PROCESS),
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, 0),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, SYS_read, 4, 0),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, SYS_write, 5, 0),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, SYS_exit, 6, 0),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, SYS_exit_group, 5, 0),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ERRNO | EPERM),
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, 16),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, STDIN_FILENO, 2, 3),
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, 16),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, STDOUT_FILENO, 0, 1),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ERRNO | EPERM)
    };
    struct sock_fprog policy = {sizeof instructions / sizeof *instructions, instructions};
    if (prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) ||
        syscall(SYS_seccomp, SECCOMP_SET_MODE_FILTER, 0, &policy) ||
        syscall(SYS_getpid) != -1 || errno != EPERM)
        _exit(3);
}

static size_t fill(unsigned char *dest)
{
    ssize_t n;
    do n = read(0, dest, BLOCK); while (n < 0 && errno == EINTR);
    if (n < 0) _exit(1);
    return (size_t)n;
}

static void flush(void)
{
    size_t done = 0;
    while (done < pending) {
        ssize_t n = write(1, output + done, pending - done);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) _exit(1);
        done += (size_t)n;
    }
    pending = 0;
}

static void append(const unsigned char *src, size_t n)
{
    while (n) {
        size_t take = n < BLOCK - pending ? n : BLOCK - pending;
        memcpy(output + pending, src, take);
        pending += take;
        if (pending == BLOCK) flush();
        src += take;
        n -= take;
    }
}

static void process(void);
int main(void)
{
    restrict_worker();
    process();
    flush();
    _exit(0);
}
enum { IMAGE_LIMIT = 64 * 1024 * 1024 };
static unsigned char ppm[IMAGE_LIMIT + BLOCK], png[IMAGE_LIMIT + 131072];
static size_t cursor, size;
static uint32_t table[256];

static int space(unsigned char c)
{
    return c == ' ' || (c >= 9 && c <= 13);
}

static unsigned natural(void)
{
    while (cursor < size) {
        if (ppm[cursor] == '#') {
            while (cursor < size && ppm[cursor] != '\n') ++cursor;
        } else if (space(ppm[cursor])) {
            ++cursor;
        } else break;
    }
    unsigned value = 0;
    while (cursor < size && ppm[cursor] >= '0' && ppm[cursor] <= '9') {
        value = value * 10 + ppm[cursor++] - '0';
        if (value > 8192) _exit(2);
    }
    if (!value || cursor == size || !space(ppm[cursor++])) _exit(2);
    return value;
}

static void bigend(unsigned char *dst, uint32_t value)
{
    for (int j = 3; j >= 0; --j) {
        dst[j] = value & 255;
        value >>= 8;
    }
}

static void chunk_crc(size_t start, size_t end)
{
    uint32_t crc = UINT32_MAX;
    for (size_t j = start; j < end; j++)
        crc = (crc >> 8) ^ table[(crc ^ png[j]) & 255];
    bigend(png + end, ~crc);
}

static void process(void)
{
    for (;;) {
        size_t n = fill(ppm + size);
        if (!n) break;
        size += n;
        if (size > IMAGE_LIMIT) _exit(2);
    }
    if (size < 11 || memcmp(ppm, "P6", 2) || !space(ppm[2])) _exit(2);
    cursor = 3;
    unsigned width = natural();
    unsigned height = natural();
    if (natural() != 255 || size - cursor != (size_t)3 * width * height) _exit(2);

    for (unsigned i = 0; i < 256; ++i) {
        uint32_t crc = i;
        for (unsigned j = 0; j < 8; ++j)
            crc = (crc >> 1) ^ ((crc & 1) ? 0xedb88320U : 0);
        table[i] = crc;
    }
    memcpy(png, "\211PNG\r\n\032\n", 8);
    bigend(png + 8, 13);
    memcpy(png + 12, "IHDR", 4);
    bigend(png + 16, width);
    bigend(png + 20, height);
    png[24] = 8;
    png[25] = GRAY ? 0 : 2;
    chunk_crc(12, 29);
    memcpy(png + 37, "IDAT\x78\x01", 6);

    size_t at = 43;
    unsigned a = 1, b = 0;
    for (unsigned y = 0; y < height; ++y) {
        unsigned row_len = 1 + width * (GRAY ? 1 : 3);
        png[at++] = (y + 1 == height);
        png[at++] = row_len;
        png[at++] = row_len >> 8;
        png[at++] = ~row_len;
        png[at++] = (~row_len) >> 8;
        size_t start = at;
        png[at++] = 0;  /* PNG filter type 0 */
        unsigned sy = FLIP ? height - 1 - y : y;
        for (unsigned x = 0; x < width; ++x) {
            unsigned sx = MIRROR ? width - 1 - x : x;
            const unsigned char *pixel = ppm + cursor + 3 * (sy * width + sx);
            unsigned mask = INVERT ? 255 : 0;
            unsigned red = pixel[0] ^ mask, green = pixel[1] ^ mask, blue = pixel[2] ^ mask;
            if (GRAY) {
                png[at++] = (77 * red + 150 * green + 29 * blue + 128) >> 8;
            } else {
                png[at++] = red;
                png[at++] = green;
                png[at++] = blue;
            }
        }
        for (size_t i = start; i < at; ++i) {
            a = (a + png[i]) % 65521;
            b = (b + a) % 65521;
        }
    }
    bigend(png + at, (b << 16) | a);
    at += 4;
    bigend(png + 33, at - 41);
    chunk_crc(37, at);
    at += 4;
    memcpy(png + at, "\0\0\0\0IEND\xae\x42\x60\x82", 12);
    append(png, at + 12);
}
