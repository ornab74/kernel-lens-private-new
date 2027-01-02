/* Recovered from 9a484db59d3ba84afc297544b6a1a088dd36c0a0b9ff24e7aacceb4f194c1cca. */
#define LARGE_IO 1
#define COLUMN 2
#define OUTPUT HISTOGRAM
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
enum { STATS, HISTOGRAM };
static uint64_t bins[65536], count, total;
static uint32_t minimum, maximum;

static inline int compare(uint32_t a, uint32_t b)
{
    return (a > b) - (a < b);
}

static int transform(uint32_t *value)
{
    uint32_t x = *value;
    if (compare(x, 64u) < 0) return 0;
    x /= 64u;
    *value = x;
    return 1;
}

static void record(const unsigned char *line, size_t len)
{
    if (len && line[len - 1] == '\r') --len;
    const unsigned char *pos = line, *end = line + len;
    for (unsigned field = 1; field != COLUMN; ++field) {
        pos = memchr(pos, '\t', end - pos);
        if (!pos) _exit(2);
        ++pos;
    }
    if (pos == end || *pos == '\t') _exit(2);
    uint32_t x = 0;
    while (pos < end && *pos != '\t') {
        unsigned digit = *pos++ - '0';
        if (digit > 9 || x > (UINT32_MAX - digit) / 10) _exit(2);
        x = x * 10 + digit;
    }
    if (!transform(&x)) return;
    if (OUTPUT == HISTOGRAM) {
        if (x >= 65536 || bins[x] == UINT64_MAX) _exit(2);
        ++bins[x];
    } else {
        if (count == UINT64_MAX || total > UINT64_MAX - x) _exit(2);
        if (!count || x < minimum) minimum = x;
        if (!count || x > maximum) maximum = x;
        total += x;
        ++count;
    }
}

static void process(void)
{
    records('\n');
    if (OUTPUT == HISTOGRAM) {
        for (unsigned x = 0; x < 65536; ++x) {
            if (!bins[x]) continue;
            decimal(x);
            put('\t');
            decimal(bins[x]);
            put('\n');
        }
    } else {
        decimal(count);
        put('\t');
        decimal(total);
        put('\t');
        if (count) decimal(minimum);
        else put('-');
        put('\t');
        if (count) decimal(maximum);
        else put('-');
        put('\n');
    }
}
