/* Recovered from a92dc6b3873a46be00c8bdd6b9facedb791794d817f45aadcf69502634c82f39. */
#define GROUP_CLASSES 0
#define CSV 1
#define RANGES 1
#define SKIP_BAD 0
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
struct totals {
    uint64_t count, sum, low, high;
};
static struct totals buckets[600];

static int parse(const unsigned char *s, size_t n, unsigned *code, uint64_t *length)
{
    if (n && s[n-1] == '\r') --n;
    size_t pos = 0;
    while (pos < n && s[pos] != '"') ++pos;
    if (pos == n) return 0;
    ++pos;
    while (pos < n && s[pos] != '"') {
        if (s[pos] == '\\') ++pos;
        ++pos;
    }
    if (pos + 7 > n || s[pos+1] != ' ' || s[pos+5] != ' ') return 0;
    pos += 2;
    unsigned status = 0;
    for (unsigned i = 0; i < 3; ++i) {
        unsigned digit = s[pos++] - '0';
        if (digit > 9) return 0;
        status = status * 10 + digit;
    }
    if (status < 100 || status > 599) return 0;
    ++pos;
    uint64_t bytes = 0;
    if (s[pos] == '-') {
        ++pos;
    } else {
        if (s[pos] == ' ') return 0;
        while (pos < n && s[pos] != ' ') {
            unsigned digit = s[pos++] - '0';
            if (digit > 9) return 0;
            bytes = 10 * bytes + digit;
            if (bytes > UINT32_MAX) return 0;
        }
    }
    if (pos < n && s[pos] != ' ') return 0;
    *code = status;
    *length = bytes;
    return 1;
}

static void record(const unsigned char *line, size_t n)
{
    unsigned code;
    uint64_t length;
    if (!parse(line, n, &code, &length)) {
        if (!SKIP_BAD) _exit(2);
        return;
    }
    struct totals *t = &buckets[GROUP_CLASSES ? code / 100 : code];
    if (++t->count == 0 || length > UINT64_MAX - t->sum) _exit(2);
    t->sum += length;
    if (t->count == 1 || length < t->low) t->low = length;
    if (length > t->high) t->high = length;
}

static void field(uint64_t value)
{
    put(CSV ? ',' : '\t');
    decimal(value);
}

static void process(void)
{
    records('\n');
    for (unsigned i = 0; i < 600; ++i) {
        const struct totals *t = &buckets[i];
        if (!t->count) continue;
        decimal(i);
        field(t->count);
        field(t->sum);
        if (RANGES) {
            field(t->low);
            field(t->high);
        }
        put('\n');
    }
}
