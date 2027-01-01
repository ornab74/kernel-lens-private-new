/* Recovered from 04754cee6141d21b242e4e36d82481266dab60b0b3aa3bf2b7f687a495e382ac. */
#define VERSION_TWO 0
#define WIDE 1
#define HIGH 1
#define MANY_DEVICES 0
#define MORE_EVENTS 1
#define _GNU_SOURCE
#include <linux/filter.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <errno.h>
#include <unistd.h>

/* The exact filter from the file, and its readable decision rule. */
static struct sock_filter code[] = {
    {0x80, 0, 0, 0x00000000u},
    {0x15, 0, 16, 0x00000100u},
    {0x28, 0, 0, 0x00000000u},
    {0x15, 0, 14, 0x0000544bu},
    {0x30, 0, 0, 0x00000002u},
    {0x15, 0, 12, 0x00000001u},
    {0x30, 0, 0, 0x00000003u},
    {0x35, 0, 10, 0x00000005u},
    {0x25, 9, 0, 0x00000007u},
    {0x28, 0, 0, 0x00000004u},
    {0x35, 0, 7, 0x00000001u},
    {0x25, 6, 0, 0x00000010u},
    {0x30, 0, 0, 0x00000006u},
    {0x35, 0, 4, 0x00000001u},
    {0x25, 3, 0, 0x00000020u},
    {0x30, 0, 0, 0x00000007u},
    {0x15, 0, 1, 0x00000000u},
    {0x06, 0, 0, 0xffffffffu},
    {0x06, 0, 0, 0x00000000u}
};

static int admit(const unsigned char *p, size_t size)
{
    if (size != (WIDE ? 256 : 32)) return 0;
    unsigned device = (p[4] << 8) | p[5];
    return p[0] == 'T' && p[1] == 'K' && p[2] == 1 + VERSION_TWO &&
        p[3] >= (HIGH ? 5 : 2) && p[3] <= 7 &&
        device >= 1 && device <= (MANY_DEVICES ? 64 : 16) &&
        p[6] >= 1 && p[6] <= (MORE_EVENTS ? 32 : 8) && p[7] == 0;
}

/* Input contains unsigned big-endian 16-bit lengths followed by each frame.
   The socket pair is local and exclusive to this process. */
int main(void)
{
    int fd[2], locked = 1;
    struct sock_fprog filter = {sizeof code / sizeof *code, code};
    if (socketpair(AF_UNIX, SOCK_DGRAM, 0, fd) ||
        setsockopt(fd[1], SOL_SOCKET, SO_ATTACH_FILTER, &filter, sizeof filter) ||
        setsockopt(fd[1], SOL_SOCKET, SO_LOCK_FILTER, &locked, sizeof locked)) return 3;
    unsigned char frame[65535], received[65535];
    for (;;) {
        int hi = getchar();
        if (hi == EOF) break;
        int lo = getchar();
        if (lo == EOF) return 2;
        size_t n = (hi << 8) | lo;
        if (fread(frame, 1, n, stdin) != n) return 2;
        if (send(fd[0], frame, n, 0) != (ssize_t)n) return 1;
        ssize_t got = recv(fd[1], received, sizeof received, MSG_DONTWAIT);
        if (got < 0 && errno != EAGAIN) return 1;
        if (admit(frame, n) != (got >= 0)) return 4;
        if (got >= 0 && ((size_t)got != n || memcmp(frame, received, n))) return 4;
        if (puts(got >= 0 ? "accept" : "drop") < 0) return 1;
    }
    return ferror(stdin) || fflush(stdout);
}
