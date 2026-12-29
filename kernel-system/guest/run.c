// SPDX-License-Identifier: GPL-2.0-only
/* A common measured boundary around fork, exec and wait. */
#include <sys/wait.h>
#include <sys/resource.h>
#include <unistd.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <errno.h>

__attribute__((noinline,noipa,section(".work_marker")))
void boundary(void)
{
        asm volatile("nop" : : : "memory");
}

static unsigned long long mono(void)
{
        struct timespec t;
        if (clock_gettime(CLOCK_MONOTONIC, &t)) abort();
        return t.tv_sec * 1000000000ULL + t.tv_nsec;
}

int main(int argc, char **argv)
{
        struct rusage usage;
        int s, result;
        pid_t child;
        if (argc < 3) return 2;
        fflush(NULL);
        unsigned long long start = mono();
        boundary();
        child = fork();
        if (child == 0) {
                execvp(argv[2], &argv[2]);
                perror(argv[2]);
                _exit(127);
        }
        if (child < 0) abort();
        do result = wait4(child, &s, 0, &usage); while (result < 0 && errno == EINTR);
        boundary();
        if (result != child) abort();
        int rc = WIFEXITED(s) ? WEXITSTATUS(s) : 128 + WTERMSIG(s);
        printf("RESULT %s %d %llu %ld %ld %ld %ld %ld\n", argv[1], rc, mono() - start,
               usage.ru_minflt, usage.ru_majflt, usage.ru_inblock, usage.ru_oublock,
               usage.ru_maxrss);
        return rc;
}
