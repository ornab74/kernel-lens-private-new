/* Recovered from e220c5a9bd7f15afb232a30f8eba6a89b800ab387bc0e5cd59e68b99be467c7a. */
#define DESCENDING 1
#define UNIQUE 1
#define NUMBERED 1
#define SKIP_BLANK 1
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
enum { RECORD_LIMIT = 1048576 };
static unsigned char buffer[RECORD_LIMIT + BLOCK];

static inline void put(unsigned char b)
{
    append(&b, 1);
}

static inline void decimal(uint64_t n)
{
    unsigned char digits[20];
    unsigned i = sizeof digits;
    do {
        digits[--i] = '0' + n % 10;
        n /= 10;
    } while (n);
    append(digits + i, sizeof digits - i);
}

static void record(const unsigned char *, size_t);
static void records(unsigned char delimiter)
{
    size_t left = 0;
    for (;;) {
        size_t n = fill(buffer + left);
        if (!n) {
            if (left) record(buffer, left);
            break;
        }
        const unsigned char *line = buffer, *p = buffer + left, *end = p + n;
        for (;;) {
            const unsigned char *sep = memchr(p, delimiter, end - p);
            if (!sep) break;
            if (sep - line > RECORD_LIMIT) _exit(2);
            record(line, sep - line);
            line = p = sep + 1;
        }
        left = end - line;
        if (left > RECORD_LIMIT) _exit(2);
        memmove(buffer, line, left);
    }
}
enum { CAPACITY = 1 << 21 };
static uint64_t keys[CAPACITY], scratch[CAPACITY];
static size_t used;
static const uint64_t bias = DESCENDING ? INT64_MAX : (UINT64_C(1) << 63);

static void record(const unsigned char *line, size_t n)
{
    if (n && line[n-1] == '\r') --n;
    if (SKIP_BLANK && !n) return;
    if (!n || used == CAPACITY) _exit(2);
    int negative = line[0] == '-';
    size_t i = negative || line[0] == '+';
    if (i == n) _exit(2);
    uint64_t value = 0, limit = (uint64_t)INT64_MAX + negative;
    for (; i < n; ++i) {
        unsigned digit = line[i] - '0';
        if (digit > 9 || value > (limit - digit) / 10) _exit(2);
        value = value * 10 + digit;
    }
    keys[used++] = (negative ? 0 - value : value) ^ bias;
}

static void process(void)
{
    records('\n');
    if (!used) return;
    uint64_t *from = keys, *to = scratch;
    for (unsigned shift = 0; shift < 64; shift += 8) {
        size_t next[256] = {0}, sum = 0;
        for (size_t i = 0; i < used; ++i)
            ++next[(from[i] >> shift) & 255];
        for (unsigned c = 0; c < 256; ++c) {
            size_t count = next[c];
            next[c] = sum;
            sum += count;
        }
        for (size_t i = 0; i < used; ++i) {
            uint64_t key = from[i];
            to[next[(key >> shift) & 255]++] = key;
        }
        uint64_t *tmp = to;
        to = from;
        from = tmp;
    }
    uint64_t position = 0;
    for (size_t i = 0; i < used; ++i) {
        if (UNIQUE && i && from[i-1] == from[i]) continue;
        if (NUMBERED) {
            decimal(++position);
            put('\t');
        }
        uint64_t value = from[i] ^ bias;
        if (value >> 63) {
            put('-');
            value = 0 - value;
        }
        decimal(value);
        put('\n');
    }
}
