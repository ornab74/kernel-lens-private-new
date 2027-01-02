// SPDX-License-Identifier: GPL-2.0-or-later
/* Only compiled into the private test initramfs. The writers are not
 * linked here and the trials require byte identities before execution. */
#ifndef GUEST
#error This test requires the disposable one-process Linux guest
#endif
#define OPENSSL_API_COMPAT 0x10100000L
#define main previous_main
#include "../kernel/measure.c"
#undef main
#include <openssl/sha.h>

struct job {
    const char *key, *writer, *input;
    size_t image_size, output_size;
    const char *image_hash, *output_hash;
};
#include "contracts.h"

static void verify(const char *path, size_t n, const char *expected_sha)
{
    unsigned char block[32768], digest[SHA256_DIGEST_LENGTH];
    SHA256_CTX context;
    CHECK(SHA256_Init(&context));
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    CHECK(fd > 2);
    size_t count = 0;
    for (;;) {
        ssize_t len = read(fd, block, sizeof block);
        CHECK(len >= 0);
        if (!len) break;
        CHECK((size_t)len <= n - count);
        count += len;
        CHECK(SHA256_Update(&context, block, len));
    }
    CHECK(count == n && !close(fd) && SHA256_Final(digest, &context));
    char text[2 * SHA256_DIGEST_LENGTH + 1];
    for (unsigned i = 0; i < SHA256_DIGEST_LENGTH; ++i)
        CHECK(snprintf(text + 2*i, 3, "%02x", digest[i]) == 2);
    CHECK(!strcmp(expected_sha, text));
}

static void invoke(const char *file, const char *in, const char *out, int expected_exit)
{
    int src = open(in, O_RDONLY | O_NOFOLLOW | O_CLOEXEC);
    int dst = open(out, O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC, 0600);
    CHECK(src > 2 && dst > 2);
    boundary();
    pid_t pid = fork();
    CHECK(pid >= 0);
    if (!pid) {
        char *args[] = { (char *)file, NULL }, *env[] = { NULL };
        if (dup2(src, 0) || dup2(dst, 1) != 1) _exit(92);
        execve(file, args, env);
        _exit(93);
    }
    int status;
    CHECK(waitpid(pid, &status, 0) == pid);
    boundary();
    CHECK(WIFEXITED(status) && WEXITSTATUS(status) == expected_exit);
    CHECK(!close(src) && !close(dst));
}

static void check_generated_policy(const char *file)
{
    int src = open(file, O_RDONLY | O_NOFOLLOW);
    CHECK(src > 2 && pread(src, worker, sizeof worker, 4160) == (ssize_t)sizeof worker);
    CHECK(!close(src) && !chdir("work"));
    int out = open("worker.cbpf", O_WRONLY | O_CREAT | O_EXCL, 0600);
    CHECK(out > 2 && write(out, worker, sizeof worker) == (ssize_t)sizeof worker && !close(out));
    check_policy();
    CHECK(!chdir("/"));
}

static void route_logs(void)
{
    struct sock_filter filter[10];
    read_file("work/gate", filter, sizeof filter);
    struct sock_fprog program = {10, filter};
    int txrx[2], locked = 1;
    socklen_t len = sizeof locked;
    FILE *errors = fopen("work/errors.log", "wx");
    int in = open("messages", O_RDONLY), decisions = open("verdicts", O_RDONLY);
    CHECK(in > 2 && decisions > 2 && errors);
    unsigned retained = 0;
    boundary();
    CHECK(!socketpair(AF_UNIX, SOCK_DGRAM, 0, txrx));
    CHECK(!setsockopt(txrx[1], SOL_SOCKET, SO_ATTACH_FILTER, &program, sizeof program));
    CHECK(!setsockopt(txrx[1], SOL_SOCKET, SO_LOCK_FILTER, &locked, sizeof locked));
    locked = 0;
    CHECK(!getsockopt(txrx[1], SOL_SOCKET, SO_LOCK_FILTER, &locked, &len) && locked == 1);
    for (int i = 0; i < 4; ++i) {
        CHECK(read(in, frames, sizeof frames) == (ssize_t)sizeof frames);
        CHECK(read(decisions, expected, sizeof expected) == (ssize_t)sizeof expected);
        for (int j = 0; j < N; ++j) {
            const unsigned char *p = frames[j].data;
            CHECK(send(txrx[0], p, WIDTH, MSG_DONTWAIT) == WIDTH);
            unsigned char dst[WIDTH];
            ssize_t n = recv(txrx[1], dst, WIDTH, MSG_DONTWAIT);
            if (!expected[j]) {
                CHECK(n == -1 && errno == EAGAIN);
                continue;
            }
            CHECK(n == WIDTH && !memcmp(dst, p, WIDTH) && admit(dst));
            size_t size = strnlen((const char *)dst+16, WIDTH-16);
            CHECK(size && fwrite(dst+16, 1, size, errors) == size && fputc('\n', errors) == '\n');
            ++retained;
        }
    }
    CHECK(!fclose(errors) && !close(txrx[0]) && !close(txrx[1]));
    boundary();
    CHECK(!close(in) && !close(decisions) && retained == 5734);
    verify("work/errors.log", ERROR_BYTES, ERROR_SHA);
    printf("GATE %d %u locked\n", 4*N, retained);
}

static void exercise(void)
{
    CHECK(!setgroups(0, NULL) && !setgid(65534) && !setuid(65534));
    CHECK(!prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0));
    CHECK(geteuid() == 65534 && getegid() == 65534 && getgroups(0, NULL) == 0);
    puts("CHECK unprivileged 65534 65534");
    boundary();
    boundary();
    puts("MARK start");
    invoke("./tables", "bad.prompt", "work/rejected", 2);
    struct stat st;
    CHECK(!stat("work/rejected", &st) && !st.st_size);
    puts("CHECK invalid 2 0");
    for (size_t i = 0; i < sizeof jobs / sizeof *jobs; ++i) {
        const struct job *j = &jobs[i];
        char prompt[64], name[64], output[64];
        snprintf(prompt, sizeof prompt, "%s.prompt", j->key);
        snprintf(name, sizeof name, "work/%s", j->key);
        snprintf(output, sizeof output, "work/%s.out", j->key);
        invoke(j->writer, prompt, name, 0);
        verify(name, j->image_size, j->image_hash);
        printf("CHECK created %s %zu %s\n", j->key, j->image_size, j->image_hash);
        if (!strcmp(j->key, "gate")) {
            CHECK(!stat(name, &st) && !(st.st_mode & 0111));
            route_logs();
            continue;
        }
        CHECK(j->image_size == 4608 && !chmod(name, 0700));
        if (!strcmp(j->key, "find")) check_generated_policy(name);
        invoke(name, j->input, output, 0);
        verify(output, j->output_size, j->output_hash);
        printf("APP %s %zu %s\n", j->key, j->output_size, j->output_hash);
    }
    boundary();
    boundary();
    puts("MARK finish");
}

int main(void)
{
    if (getpid() != 1) return 1;
    setbuf(stdout, NULL);
    struct utsname uts;
    CHECK(!uname(&uts));
    printf("GUEST %s\n", uts.release);
    CHECK(!mkdir("work", 0700) && !chown("work", 65534, 65534));
    pid_t pid = fork();
    CHECK(pid >= 0);
    if (!pid) {
        exercise();
        _exit(0);
    }
    int status;
    if (waitpid(pid, &status, 0) == pid && WIFEXITED(status) && !WEXITSTATUS(status))
        puts("GUEST_OK");
    else puts("GUEST_FAILED");
    reboot(RB_AUTOBOOT);
    return 1;
}
