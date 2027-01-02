// SPDX-License-Identifier: GPL-2.0-only
/* Isolated-guest checking supervisor. No shell, network, shared mount or caller-supplied command. */
#define _GNU_SOURCE
#define OPENSSL_API_COMPAT 0x10100000L
#include <fcntl.h>
#include <grp.h>
#include <openssl/sha.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/reboot.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/utsname.h>
#include <sys/wait.h>
#include <unistd.h>

static void finish(void)
{
    fflush(NULL);
    reboot(RB_AUTOBOOT);
    _exit(1);
}

#define CHECK(test) do { if (!(test)) { printf("PROOF FAIL line=%d\n",__LINE__); finish(); } } while (0)

static void run(int writer, const char *source)
{
    const char *name = writer ? "/emit" : "/app";
    const char *target = writer ? "/app" : "/result";
    int in = open(source,O_RDONLY|O_CLOEXEC);
    int out = open(target,O_CREAT|O_WRONLY|O_CLOEXEC|O_EXCL,0600);
    CHECK(in>=3 && out>=3);
    pid_t pid=fork();
    CHECK(pid>=0);
    if (!pid) {
        char *argv[] = {(char *)name,NULL};
        char *env[] = {NULL};
        rlim_t max = writer ? (512U<<10) : (32U<<20);
        struct rlimit limits = {max,max};
        if (dup2(in,0)!=0 || dup2(out,1)!=1 || setrlimit(RLIMIT_FSIZE,&limits) ||
            setgroups(0,NULL) || setgid(65534) || setuid(65534) ||
            prctl(PR_SET_NO_NEW_PRIVS,1,0,0,0) || getuid()!=65534 || getgid()!=65534)
            _exit(120);
        alarm(180);
        execve(name,argv,env);
        _exit(121);
    }
    int status;
    CHECK(!close(in) && !close(out));
    CHECK(waitpid(pid,&status,0)==pid);
    if (!WIFEXITED(status) || WEXITSTATUS(status))
        printf("PROOF CHILD writer=%d input=%s status=%d\n",writer,source,status);
    CHECK(WIFEXITED(status) && !WEXITSTATUS(status));
}

static void verify_image(const char *expected)
{
    unsigned char buffer[16384];
    unsigned char digest[SHA256_DIGEST_LENGTH];
    char actual[SHA256_DIGEST_LENGTH*2+1];
    FILE *f=fopen("/app","rb");
    CHECK(f);
    SHA256_CTX hash;
    CHECK(SHA256_Init(&hash));
    size_t n,total=0;
    while ((n=fread(buffer,1,sizeof(buffer),f))) {
        total+=n;
        CHECK(total<=(512U<<10) && SHA256_Update(&hash,buffer,n));
    }
    CHECK(total>0 && feof(f) && !ferror(f) && !fclose(f));
    CHECK(SHA256_Final(digest,&hash));
    for (int i=0;i<SHA256_DIGEST_LENGTH;++i)
        snprintf(actual+2*i,3,"%02x",digest[i]);
    CHECK(!strcmp(actual,expected));
    CHECK(!chmod("/app",0555));
}

static size_t compare(const char *expected)
{
    unsigned char x[16384], y[16384];
    FILE *a=fopen("/result","rb"), *b=fopen(expected,"rb");
    size_t total=0;
    CHECK(a && b);
    for (;;) {
        size_t n=fread(x,1,sizeof(x),a);
        CHECK(n==fread(y,1,sizeof(y),b) && !memcmp(x,y,n));
        total+=n;
        if (n<sizeof(x)) break;
    }
    CHECK(feof(a) && feof(b) && !ferror(a) && !ferror(b));
    CHECK(!fclose(a) && !fclose(b) && !unlink("/result"));
    return total;
}

int main(void)
{
    if (getpid()!=1) return 2;
    setvbuf(stdout,NULL,_IONBF,0);
    struct utsname sysinfo;
    CHECK(!uname(&sysinfo));
    printf("PROOF LINUX %s\n",sysinfo.release);
    FILE *manifest=fopen("/inventory","re");
    CHECK(manifest);
    unsigned count=0, cases=0;
    CHECK(fscanf(manifest,"%u %u",&count,&cases)==2);
    CHECK(count>0 && count<=100 && cases>=2 && cases<=3);
    for (unsigned i=0; i<count; i++) {
        char name[70], digest[65], path[80];
        unsigned data;
        CHECK(fscanf(manifest,"%69s %64s %u",name,digest,&data)==3);
        CHECK(strlen(digest)==64 && data<64);
        snprintf(path,sizeof(path),"/p%u",i);
        run(1,path);
        verify_image(digest);
        size_t total=0;
        for (unsigned j=0; j<cases; j++) {
            snprintf(path,sizeof(path),"/i%u_%u",data,j);
            run(0,path);
            snprintf(path,sizeof(path),"/o%u_%u",data,j);
            total+=compare(path);
        }
        CHECK(!unlink("/app"));
        printf("PROOF APP %s %s %u %zu\n",name,digest,cases,total);
    }
    CHECK(!fclose(manifest));
    printf("PROOF DONE %u %u\n",count,count*cases);
    finish();
    return 0;
}
