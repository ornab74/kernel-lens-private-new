// SPDX-License-Identifier: GPL-2.0-only
/* Guest integration check. One live child per transcript, with replies checked before each next write. */
#define main batch_only_main
#include "init.c"
#undef main

static uint32_t word(FILE *f)
{
    uint32_t n;
    CHECK(fread(&n,sizeof(n),1,f)==1);
    return n;
}

static size_t conversation(const char *path)
{
    int up[2],down[2],status;
    FILE *f=fopen(path,"re");
    CHECK(f && !pipe2(up,O_CLOEXEC) && !pipe2(down,O_CLOEXEC));
    pid_t pid=fork();
    CHECK(pid>=0);
    if (!pid) {
        char *argv[]={(char *)"/app",NULL},*env[]={NULL};
        if (dup2(up[0],0)!=0 || dup2(down[1],1)!=1 ||
            setgroups(0,NULL) || setgid(65534) || setuid(65534) ||
            prctl(PR_SET_NO_NEW_PRIVS,1,0,0,0) || getuid()!=65534 || getgid()!=65534)
            _exit(120);
        alarm(180);
        execve(argv[0],argv,env);
        _exit(121);
    }
    CHECK(!close(up[0]) && !close(down[1]));
    size_t total=0;
    uint32_t turns=word(f);
    CHECK(turns && turns<=50000);
    static unsigned char in[4096],want[4096],out[4096];
    for (uint32_t t=0; t<turns; t++) {
        uint32_t n=word(f),m=word(f);
        CHECK(n && n<=sizeof(in) && m && m<=sizeof(out));
        CHECK(fread(in,1,n,f)==n && fread(want,1,m,f)==m);
        CHECK(in[n-1]=='\n' && want[m-1]=='\n');
        size_t sent=0,got=0;
        while (sent<n) {
            ssize_t nw=write(up[1],in+sent,n-sent);
            CHECK(nw>0);
            sent+=(size_t)nw;
        }
        while (got<m) {
            ssize_t nr=read(down[0],out+got,sizeof(out)-got);
            CHECK(nr>0 && (size_t)nr<=m-got);
            got+=(size_t)nr;
        }
        CHECK(!memcmp(out,want,m));
        total+=m;
    }
    CHECK(fgetc(f)==EOF && feof(f) && !ferror(f) && !fclose(f));
    CHECK(!close(up[1]));
    CHECK(read(down[0],out,1)==0 && !close(down[0]));
    CHECK(waitpid(pid,&status,0)==pid && WIFEXITED(status) && WEXITSTATUS(status)==0);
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
    unsigned count=0,cases=0;
    CHECK(fscanf(manifest,"%u %u",&count,&cases)==2);
    CHECK(count && count<=100 && cases==3);
    for (unsigned i=0;i<count;i++) {
        char name[70],digest[65],path[80];
        unsigned data;
        CHECK(fscanf(manifest,"%69s %64s %u",name,digest,&data)==3);
        CHECK(strlen(digest)==64 && data<64);
        snprintf(path,sizeof(path),"/p%u",i);
        run(1,path);
        verify_image(digest);
        size_t total=0;
        for (unsigned j=0;j<cases;j++) {
            snprintf(path,sizeof(path),"/turns%u_%u",data,j);
            total+=conversation(path);
        }
        CHECK(!unlink("/app"));
        printf("PROOF APP %s %s %u %zu\n",name,digest,cases,total);
    }
    CHECK(!fclose(manifest));
    printf("PROOF DONE %u %u\n",count,count*cases);
    finish();
    return 0;
}
