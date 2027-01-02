// SPDX-License-Identifier: GPL-2.0-or-later
/* Paired generation and verified individual export. The only executable
 * launched during a measurement is the frozen, restricted batch writer.
 * The GUEST build runs exclusively inside a disposable test initramfs. */
#define OPENSSL_API_COMPAT 0x10100000L
#define main previous_main
#include "../kernel/measure.c"
#undef main
#include <openssl/sha.h>

enum { PROGRAMS = 256, BYTES = 4608 };
static unsigned char requests[1 << 20], sums[PROGRAMS][SHA256_DIGEST_LENGTH];
static size_t offsets[PROGRAMS+1];
static const int orders[][3] = {
    {1,16,256}, {1,256,16}, {16,1,256}, {16,256,1}, {256,1,16}, {256,16,1}
};

static void load_data(void)
{
    struct stat st;
    CHECK(!stat("requests", &st) && st.st_size > 0 && st.st_size <= (off_t)sizeof requests);
    size_t size = (size_t)st.st_size;
    read_file("requests", requests, size);
    read_file("digests", sums, sizeof sums);
    int n = 0;
    for (size_t i = 0; i < size; ++i) {
        if (requests[i] == '\n') {
            CHECK(n < PROGRAMS && i > offsets[n]);
            offsets[++n] = i+1;
        }
    }
    CHECK(n == PROGRAMS && offsets[n] == size);
    check_policy();
}

static void generate(int size)
{
    int fd = open("work/batch.bin", O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC, 0600);
    CHECK(fd > 2);
    for (int i = 0; i < PROGRAMS; i += size) {
        size_t length = offsets[i+size]-offsets[i];
        int src = open("work/input", O_RDWR|O_CREAT|O_TRUNC|O_NOFOLLOW|O_CLOEXEC, 0600);
        CHECK(src > 2 && write(src, requests+offsets[i], length) == (ssize_t)length);
        CHECK(lseek(src, 0, SEEK_SET) == 0);
        pid_t pid = fork();
        CHECK(pid >= 0);
        if (pid == 0) {
            char *args[] = {"./writer", NULL}, *env[] = {NULL};
            if (dup2(src, 0) != 0 || dup2(fd, 1) != 1) _exit(94);
            execve(args[0], args, env);
            _exit(95);
        }
        wait_success(pid);
        CHECK(!close(src));
    }
    struct stat st;
    CHECK(!fstat(fd, &st) && st.st_size == BYTES*PROGRAMS && !close(fd));
}

static void program_name(char *name, int number)
{
    CHECK(snprintf(name, 32, "work/app-%03d", number+1) == 12);
}

static void checked_files(void)
{
    unsigned char data[BYTES], digest[SHA256_DIGEST_LENGTH];
    int in = open("work/batch.bin", O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
    CHECK(in > 2);
    for (int j = 0; j < PROGRAMS; ++j) {
        SHA256_CTX sha;
        CHECK(read(in, data, BYTES) == BYTES && SHA256_Init(&sha) &&
              SHA256_Update(&sha, data, sizeof data) && SHA256_Final(digest, &sha));
        CHECK(!memcmp(digest, sums[j], sizeof digest));
        char name[32];
        program_name(name, j);
        int out = open(name, O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC, 0600);
        CHECK(out > 2 && write(out, data, BYTES) == BYTES);
        CHECK(!fchmod(out, 0700) && !close(out));
    }
    CHECK(read(in, data, 1) == 0 && !close(in));
}

static void trial(int rounds, int shift)
{
    load_data();
#ifdef GUEST
    boundary();
    boundary();
    puts("MARK start");
#endif
    for (int r = 0; r < rounds; ++r) {
        for (int j = 0; j < 3; ++j) {
            int size = orders[(r+shift)%6][j];
            uint64_t t0 = stamp();
            generate(size);
            uint64_t t1 = stamp();
            uint64_t t2 = stamp();
            checked_files();
            uint64_t t3 = stamp();
            printf("BATCH %d %d %d %d %lu %lu\n", r, size, PROGRAMS/size, PROGRAMS,
                   (unsigned long)(t1-t0), (unsigned long)(t3-t2));
            for (int k = 0; k < PROGRAMS; ++k) {
                char name[32];
                program_name(name, k);
                CHECK(!unlink(name));
            }
            CHECK(!unlink("work/batch.bin") && !unlink("work/input"));
        }
    }
#ifdef GUEST
    boundary();
    boundary();
    puts("MARK finish");
#endif
}

#ifdef GUEST
int main(int argc, char **argv)
{
    if (getpid() != 1 || argc != 2 || strlen(argv[1]) != 1 ||
        argv[1][0] < '0' || argv[1][0] > '5') return 1;
    int n = argv[1][0]-'0';
    setbuf(stdout, NULL);
    struct utsname uts;
    CHECK(!uname(&uts));
    printf("GUEST %s %d\n", uts.release, n);
    CHECK(!mkdir("work", 0700) && !chown("work", 65534, 65534));
    pid_t pid = fork();
    CHECK(pid >= 0);
    if (!pid) {
        CHECK(!setgroups(0, NULL) && !setgid(65534) && !setuid(65534));
        CHECK(!prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0));
        CHECK(geteuid() == 65534 && getegid() == 65534 && getgroups(0, NULL) == 0);
        puts("CHECK unprivileged 65534 65534");
        trial(6, n);
        _exit(0);
    }
    int status;
    if (waitpid(pid, &status, 0) == pid && WIFEXITED(status) && !WEXITSTATUS(status))
        puts("GUEST_OK");
    else puts("GUEST_FAILED");
    reboot(RB_AUTOBOOT);
    return 1;
}
#else
int main(void)
{
    CHECK(!mkdir("work", 0700));
    trial(42, 0);
    puts("HOST_OK");
    return 0;
}
#endif
