// SPDX-License-Identifier: GPL-2.0-or-later
/* Measurement harness. All connections are unnamed private AF_UNIX pairs.
 * GUEST builds are exclusively for the test-only initramfs. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <grp.h>
#include <linux/filter.h>
#include <linux/seccomp.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/reboot.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/utsname.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

enum { N = 4096, WIDTH = 256, BATCH = 16, MIXES = 7, ARMS = 4 };
struct packet { unsigned char data[WIDTH]; };
static struct packet frames[N], accepted[N], incoming[BATCH];
static unsigned char expected[N];
static struct sock_filter gate[19], worker[15];

#define CHECK(x) do { if (!(x)) fail(__LINE__); } while (0)
static void fail(int line)
{
    dprintf(2, "MEASUREMENT_FAILURE %d errno=%d\n", line, errno);
    _exit(100);
}

static void read_file(const char *name, void *data, size_t count)
{
    unsigned char *p = data;
    int fd = open(name, O_RDONLY | O_CLOEXEC);
    CHECK(fd >= 0);
    while (count) {
        ssize_t n = read(fd, p, count);
        CHECK(n > 0);
        p += n;
        count -= n;
    }
    unsigned char extra;
    CHECK(read(fd, &extra, 1) == 0);
    CHECK(close(fd) == 0);
}

static void wait_success(pid_t pid)
{
    int status;
    CHECK(waitpid(pid, &status, 0) == pid);
    CHECK(WIFEXITED(status) && WEXITSTATUS(status) == 0);
}

/* Exercise a copy of the exact generated worker filter, restricted to
 * our own child. The only descriptors used for transfers are /dev/null. */
static void check_policy(void)
{
    read_file("worker.cbpf", worker, sizeof worker);
    pid_t pid = fork();
    CHECK(pid >= 0);
    if (!pid) {
        int fd = open("/dev/null", O_RDWR);
        if (fd <= 2 || dup2(fd, 0) != 0 || dup2(fd, 1) != 1 || close(fd)) _exit(70);
        struct sock_fprog policy = { 15, worker };
        if (prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) ||
            syscall(SYS_seccomp, SECCOMP_SET_MODE_FILTER, 0, &policy)) _exit(71);
        char c = 'x';
        if (read(0, &c, 1) != 0 || write(1, &c, 1) != 1) _exit(72);
#define DENIED(expr) do { errno = 0; if ((expr) != -1 || errno != EPERM) _exit(73); } while (0)
        DENIED(syscall(SYS_getpid));
        DENIED(syscall(SYS_getuid));
        DENIED(read(1, &c, 1));
        DENIED(write(0, &c, 1));
        DENIED(close(-1));
        DENIED(fcntl(0, F_GETFD));
        _exit(0);
    }
    wait_success(pid);
    puts("CHECK seccomp 2 6");
}

#ifdef GUEST
__attribute__((noinline, noclone, aligned(4096), section(".work_marker")))
void boundary(void)
{
    __asm__ volatile("" ::: "memory");
}
static uint64_t stamp(void)
{
    boundary();
    return 0;
}
#else
static uint64_t stamp(void)
{
    struct timespec ts;
    CHECK(!clock_gettime(CLOCK_MONOTONIC_RAW, &ts));
    return (uint64_t)ts.tv_sec * 1000000000u + ts.tv_nsec;
}
#endif

static int admit(const unsigned char *p)
{
    unsigned int device = 256 * p[4] + p[5];
    return p[0] == 'T' && p[1] == 'K' && p[2] == 1 && p[3] >= 5 && p[3] <= 7 &&
           device >= 1 && device <= 16 && p[6] >= 1 && p[6] <= 32 && p[7] == 0;
}

static void session(int run, int mix, int arm)
{
    const int filtered = arm & 1, batched = arm & 2;
    int fds[2], delivered = 0, kept = 0;
    memset(accepted, 0, sizeof accepted);
    memset(incoming, 0, sizeof incoming);
    uint64_t before = stamp();
    CHECK(socketpair(AF_UNIX, SOCK_DGRAM | SOCK_NONBLOCK | SOCK_CLOEXEC, 0, fds) == 0);
    if (filtered) {
        struct sock_fprog program = { 19, gate };
        int lock = 1;
        socklen_t size = sizeof lock;
        CHECK(!setsockopt(fds[1], SOL_SOCKET, SO_ATTACH_FILTER, &program, sizeof program));
        CHECK(!setsockopt(fds[1], SOL_SOCKET, SO_LOCK_FILTER, &lock, sizeof lock));
        lock = 0;
        CHECK(!getsockopt(fds[1], SOL_SOCKET, SO_LOCK_FILTER, &lock, &size) && lock == 1);
    }
    struct iovec src[BATCH], dst[BATCH];
    struct mmsghdr tx[BATCH], rx[BATCH];
    if (batched) {
        memset(tx, 0, sizeof tx);
        memset(rx, 0, sizeof rx);
        for (int j = 0; j < BATCH; ++j) {
            tx[j].msg_hdr.msg_iov = &src[j];
            tx[j].msg_hdr.msg_iovlen = 1;
            src[j].iov_len = WIDTH;
            rx[j].msg_hdr.msg_iov = &dst[j];
            rx[j].msg_hdr.msg_iovlen = 1;
            dst[j] = (struct iovec){ &incoming[j], WIDTH };
        }
    }
    for (int i = 0; i < N; i += BATCH) {
        int count = 0;
        if (batched) {
            for (int j = 0; j < BATCH; ++j) src[j].iov_base = &frames[i+j];
            CHECK(sendmmsg(fds[0], tx, BATCH, 0) == BATCH);
            count = recvmmsg(fds[1], rx, BATCH, MSG_DONTWAIT, NULL);
            if (count < 0 && errno == EAGAIN) count = 0;
            CHECK(count >= 0 && count <= BATCH);
            for (int j = 0; j < count; ++j)
                CHECK(rx[j].msg_len == WIDTH && !(rx[j].msg_hdr.msg_flags & MSG_TRUNC));
        } else {
            for (int j = 0; j < BATCH; ++j)
                CHECK(send(fds[0], &frames[i+j], WIDTH, 0) == WIDTH);
            for (; count < BATCH; ++count) {
                ssize_t n = recv(fds[1], &incoming[count], WIDTH, MSG_DONTWAIT | MSG_TRUNC);
                if (n < 0 && errno == EAGAIN) break;
                CHECK(n == WIDTH);
            }
        }
        delivered += count;
        for (int j = 0; j < count; ++j) {
            if (admit(incoming[j].data)) accepted[kept++] = incoming[j];
        }
    }
    CHECK(recv(fds[1], incoming, WIDTH, MSG_DONTWAIT) < 0 && errno == EAGAIN);
    CHECK(!close(fds[0]) && !close(fds[1]));
    uint64_t elapsed = stamp() - before;
    int k = 0;
    for (int i = 0; i < N; ++i) {
        if (expected[i]) {
            CHECK(k < kept && !memcmp(&frames[i], &accepted[k], WIDTH));
            ++k;
        }
    }
    CHECK(k == kept && delivered == (filtered ? k : N));
    printf("GATE %d %d %d %d %d %llu\n", run, mix, arm, delivered, kept,
           (unsigned long long)elapsed);
}

static void telemetry(int run)
{
    read_file("gate.cbpf", gate, sizeof gate);
    for (int i = 0; i < MIXES; ++i) {
        int mix = (i + run) % MIXES;
        char name[64];
        snprintf(name, sizeof name, "frames-%d", mix);
        read_file(name, frames, sizeof frames);
        snprintf(name, sizeof name, "expected-%d", mix);
        read_file(name, expected, sizeof expected);
        for (int j = 0; j < N; ++j)
            CHECK(expected[j] == admit(frames[j].data));
        for (int j = 0; j < ARMS; ++j) {
            int arm = (run + mix + (run % 8 < 4 ? j : ARMS-1-j)) % ARMS;
            session(run, mix, arm);
        }
    }
}

#ifdef GUEST
static void application(const char *kind, int large)
{
    char app[64], file[64];
    snprintf(app, sizeof app, "./%s-%d", kind, large);
    snprintf(file, sizeof file, "%s.in", kind);
    int from = open(file, O_RDONLY | O_CLOEXEC);
    int out = open("work/out", O_RDWR | O_CREAT | O_TRUNC | O_CLOEXEC, 0600);
    CHECK(from > 2 && out > 2);
    boundary();
    pid_t pid = fork();
    CHECK(pid >= 0);
    if (pid == 0) {
        char *args[] = {app, NULL}, *env[] = {NULL};
        if (dup2(from, 0) != 0 || dup2(out, 1) != 1) _exit(91);
        execve(app, args, env);
        _exit(92);
    }
    wait_success(pid);
    boundary();
    CHECK(lseek(out, 0, SEEK_SET) == 0);
    snprintf(file, sizeof file, "%s.out", kind);
    int truth = open(file, O_RDONLY | O_CLOEXEC);
    CHECK(truth > 2);
    unsigned char a[4096], b[4096];
    size_t total = 0;
    for (;;) {
        ssize_t n = read(truth, a, sizeof a);
        CHECK(n >= 0 && read(out, b, sizeof b) == n && !memcmp(a, b, (size_t)n));
        if (!n) break;
        total += n;
    }
    CHECK(!close(truth) && !close(out) && !close(from));
    printf("APP %s %d %zu\n", kind, large, total);
}

static void guest(int run)
{
    CHECK(!setgroups(0, NULL) && !setgid(65534) && !setuid(65534) && getuid() == 65534);
    CHECK(!prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0));
    check_policy();
    boundary();
    boundary();
    puts("MARK start");
    const char *names[] = {"find", "sort", "http", "png"};
    for (int i = 0; i < 4; ++i) {
        int slot = (i+run) % 4;
        int first = (run+slot) % 2;
        application(names[slot], first);
        application(names[slot], 1-first);
    }
    application("symbols", 1);
    application("requests", 1);
    telemetry(run);
    boundary();
    boundary();
    puts("MARK finish");
}

int main(int argc, char **argv)
{
    if (getpid() != 1 || argc != 2) return 1;
    setbuf(stdout, NULL);
    int run = atoi(argv[1]);
    struct utsname uts;
    CHECK(uname(&uts) == 0);
    printf("GUEST %s %d\n", uts.release, run);
    CHECK(!mkdir("work", 0700) && !chown("work", 65534, 65534));
    pid_t pid = fork();
    CHECK(pid >= 0);
    if (!pid) {
        guest(run);
        _exit(0);
    }
    int code;
    if (waitpid(pid, &code, 0) == pid && code == 0) puts("GUEST_OK");
    else puts("GUEST_FAILED");
    reboot(RB_AUTOBOOT);
    return 1;
}
#else
int main(int argc, char **argv)
{
    if (argc != 3) return 1;
    int start = atoi(argv[1]), end = atoi(argv[2]);
    CHECK(start >= 0 && end > start && end <= 256);
    check_policy();
    for (int i = start; i < end; ++i) telemetry(i);
    puts("HOST_OK");
    return 0;
}
#endif
