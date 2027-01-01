/* Recovered from 4b251b9c052ad764bb00e297ddc469f69aeba4e05b406e8016c7a7364fa632c5. */
#define COUNT 1
#define INVERT 0
#define NUL 0
#define FOLD 1
#define LARGE_IO 1
static const unsigned char needle[] = {101, 114, 114, 111, 114};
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
static uint64_t masks[256], total;

static unsigned char fold(unsigned char c)
{
    return FOLD && c >= 'A' && c <= 'Z' ? c + 32 : c;
}

static void record(const unsigned char *line, size_t n)
{
    uint64_t state = 0;
    int matched = 0;
    for (size_t i = 0; i < n; ++i) {
        state = ((state << 1) | 1) & masks[line[i]];
        if (state & (UINT64_C(1) << (sizeof needle - 1))) {
            matched = 1;
            break;
        }
    }
    if (matched == INVERT) return;
    if (COUNT) {
        if (++total == 0) _exit(2);
    } else {
        append(line, n);
        put(NUL ? 0 : '\n');
    }
}

static void process(void)
{
    for (unsigned c = 0; c < 256; ++c)
        for (size_t i = 0; i < sizeof needle; ++i)
            if (fold(c) == fold(needle[i])) masks[c] |= UINT64_C(1) << i;
    records(NUL ? 0 : '\n');
    if (COUNT) {
        decimal(total);
        put('\n');
    }
}
