// SPDX-License-Identifier: GPL-2.0-or-later
/* Reuse the original supervisor, privilege drop, marker, process interval,
 * exact file checks and the independent seccomp tests. No network devices.
 * The old main is not an entry point. Only the application pairs are run. */
#ifndef GUEST
#error This file is only for a disposable Linux guest
#endif
#define main prior_entry
#include "../kernel/measure.c"
#undef main

static void compare(int round)
{
    CHECK(!setgroups(0, NULL) && !setgid(65534) && !setuid(65534) && getuid() == 65534);
    CHECK(!prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0));
    check_policy();
    const char *names[] = {"find", "sort", "http", "png", "symbols", "requests"};
    boundary();
    boundary();
    puts("MARK start");
    for (int i = 0; i < 6; ++i) {
        int slot = (i + round) % 6;
        int first = (round+slot) & 1;
        application(names[slot], first);
        application(names[slot], 1-first);
    }
    boundary();
    boundary();
    puts("MARK finish");
}

int main(int argc, char **argv)
{
    if (getpid() != 1 || argc != 2) return 1;
    setbuf(stdout, NULL);
    int round = atoi(argv[1]);
    struct utsname uts;
    CHECK(uname(&uts) == 0);
    printf("GUEST %s %d\n", uts.release, round);
    CHECK(!mkdir("work", 0700) && !chown("work", 65534, 65534));
    pid_t pid = fork();
    CHECK(pid >= 0);
    if (!pid) {
        compare(round);
        _exit(0);
    }
    int code;
    if (waitpid(pid, &code, 0) == pid && code == 0) puts("GUEST_OK");
    else puts("GUEST_FAILED");
    reboot(RB_AUTOBOOT);
    return 1;
}
