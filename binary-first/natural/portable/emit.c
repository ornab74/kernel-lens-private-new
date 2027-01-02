// SPDX-License-Identifier: GPL-2.0-only
/* Portable inference for checked ACT1 plans. Linux x86-64. Writes bytes only. */
#include <elf.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#if !defined(__x86_64__) || !defined(__linux__) || __BYTE_ORDER__ != __ORDER_LITTLE_ENDIAN__
#error requires little-endian Linux x86-64
#endif

enum { PAGE_BYTES=4096, POOL_OFFSET=512, ENTRY=65536, SERVICE=1048576,
       SLOTS=256, TABLES=16, MAX_OPS=2048, MAX_TEXTS=MAX_OPS*3, MAX_POOL=60000 };
typedef uint8_t Byte;

struct term { Byte pos, shift, mask, scale; };
struct interval {
    Byte size, count;
    Byte bias[10];
    struct term change[8];
};
struct action {
    char signature[5];
    unsigned terminal;
    unsigned service;
    struct interval left, right;
};
#include <model.h>

struct block {
    const struct action *action;
    const struct interval *args[3];
    uint64_t values[3];
    unsigned n, target, save, address;
};

static struct block program[MAX_OPS];
static Byte plan[131072], result[524288];
static Byte reads[SLOTS], writes[SLOTS], tables[TABLES], literals[MAX_TEXTS+1];
static unsigned starts[MAX_TEXTS+1], lengths[MAX_TEXTS+1];
static size_t position, available;
static unsigned count, strings, pool_size;

static void require(int value)
{
    if (!value) exit(2);
}

static unsigned align_page(unsigned n)
{
    return (n+PAGE_BYTES-1) & ~(PAGE_BYTES-1);
}

static uint64_t take(size_t n)
{
    uint64_t value=0;
    require(n<=sizeof(value) && n<=available-position);
    memcpy(&value,plan+position,n);
    position+=n;
    return value;
}

static int valid_utf8(const Byte *s, unsigned n)
{
    for (unsigned i=0; i<n;) {
        unsigned c=s[i++];
        if (c<128) continue;
        if (c<194 || c>244) return 0;
        unsigned need = c<224 ? 1 : c<240 ? 2 : 3;
        if (n-i < need) return 0;
        if ((c==224 && s[i]<160) || (c==237 && s[i]>159) ||
            (c==240 && s[i]<144) || (c==244 && s[i]>143)) return 0;
        while (need--) if ((s[i++]&192)!=128) return 0;
    }
    return 1;
}

static void read_pool(void)
{
    Byte *p=result+POOL_OFFSET;
    memcpy(p,&strings,4);
    pool_size=4;
    for (unsigned i=1; i<=strings; ++i) {
        unsigned n=(unsigned)take(2);
        require(n>0 && n<=4096 && n<=available-position && pool_size+4+n<=MAX_POOL);
        require(valid_utf8(plan+position,n));
        for (unsigned j=1; j<i; ++j)
            if (lengths[j]==n) require(memcmp(plan+position,plan+starts[j],n)!=0);
        starts[i]=(unsigned)position;
        lengths[i]=n;
        memcpy(p+pool_size,&n,4);
        memcpy(p+pool_size+4,plan+position,n);
        position+=n;
        pool_size+=4+n;
    }
}

static void decode_fields(struct block *b)
{
    unsigned op=(unsigned)take(1);
    require(op<NOPS);
    b->action=&selector[op];
    b->target=MAX_OPS;
    for (const char *s=b->action->signature; *s; ++s) {
        switch (*s) {
        case 'd':
            b->save=(unsigned)take(1)+16;
            writes[b->save-16]=1;
            break;
        case 'l':
            b->target=(unsigned)take(2);
            require(b->target<count);
            break;
        case 'a': case 'v': {
            unsigned kind=*s=='a' ? 2 : (unsigned)take(1);
            require(kind<3 && b->n<3);
            uint64_t x;
            if (*s=='a') {
                x=take(1);
                require(x<TABLES);
                tables[x]=1;
            } else if (kind==0) {
                x=take(1);
                reads[x]=1;
                x+=16;
            } else if (kind==1) {
                x=take(8);
            } else {
                x=take(2);
                require(x<=strings);
                literals[x]=1;
            }
            b->args[b->n]=&input[b->n][kind];
            b->values[b->n++]=x;
            break;
        }
        default: exit(2);
        }
    }
}

static unsigned layout(void)
{
    require(take(4)==0x31544341u); /* ACT1 */
    count=(unsigned)take(2);
    strings=(unsigned)take(2);
    require(count>0 && count<=MAX_OPS && strings<=MAX_TEXTS);
    read_pool();
    unsigned location=ENTRY+sizeof(entry);
    for (unsigned i=0; i<count; ++i) {
        struct block *b=&program[i];
        decode_fields(b);
        b->address=location;
        location+=b->action->left.size+b->action->right.size;
        for (unsigned j=0; j<b->n; ++j) location+=b->args[j]->size;
        if (b->save) location+=destination.size;
        require(location<=SERVICE);
    }
    require(position==available && program[count-1].action->terminal);
    for (unsigned i=0; i<SLOTS; ++i) {
        require(!reads[i] || writes[i]);
        require(!i || !writes[i] || writes[i-1]);
    }
    for (unsigned i=1; i<TABLES; ++i) require(!tables[i] || tables[i-1]);
    for (unsigned i=1; i<=strings; ++i) require(literals[i]);
    return location-ENTRY;
}

static unsigned predict(Byte *p, const struct interval *w, uint64_t value)
{
    memcpy(p,w->bias,w->size);
    for (unsigned j=0; j<w->count; ++j) {
        struct term t=w->change[j];
        p[t.pos]+=(Byte)(((value>>t.shift)&t.mask)*t.scale);
    }
    return w->size;
}

static void generate(Byte *text, unsigned size)
{
    memcpy(text,entry,sizeof(entry));
    unsigned i=sizeof(entry);
    for (unsigned k=0; k<count; ++k) {
        const struct block *b=&program[k];
        const struct action *a=b->action;
        require(b->address==ENTRY+i);
        uint32_t limit=SERVICE+LIMIT_OFFSET-(ENTRY+i+a->left.size);
        i+=predict(text+i,&a->left,limit);
        for (unsigned j=0; j<b->n; ++j)
            i+=predict(text+i,b->args[j],b->values[j]);
        unsigned goal=b->target==MAX_OPS ? SERVICE+a->service : program[b->target].address;
        uint32_t delta=goal-(ENTRY+i+a->right.size);
        i+=predict(text+i,&a->right,delta);
        if (b->save) i+=predict(text+i,&destination,b->save);
    }
    require(i==size);
}

static Elf64_Phdr segment(unsigned off, unsigned addr, unsigned len, unsigned mem, unsigned mode)
{
    return (Elf64_Phdr){ .p_type=PT_LOAD,.p_flags=mode,.p_offset=off,.p_vaddr=addr,.p_paddr=addr,
                         .p_filesz=len,.p_memsz=mem,.p_align=PAGE_BYTES };
}

static unsigned image(void)
{
    unsigned size=layout();
    unsigned ro=POOL_OFFSET+pool_size, start=align_page(ro), lib=start+align_page(size);
    unsigned bss=SERVICE+align_page(sizeof(services));
    require(lib+sizeof(services)<=sizeof(result));
    Elf64_Ehdr header={.e_ident={0x7f,'E','L','F',ELFCLASS64,ELFDATA2LSB,EV_CURRENT},
        .e_type=ET_DYN,.e_machine=EM_X86_64,.e_version=EV_CURRENT,.e_entry=ENTRY,
        .e_phoff=sizeof(Elf64_Ehdr),.e_ehsize=sizeof(Elf64_Ehdr),
        .e_phentsize=sizeof(Elf64_Phdr),.e_phnum=5};
    Elf64_Phdr segments[]={
        segment(0,0,ro,ro,PF_R), segment(start,ENTRY,size,size,PF_R|PF_X),
        segment(lib,SERVICE,sizeof(services),sizeof(services),PF_R|PF_X),
        segment(0,bss,0,STATE_BYTES,PF_R|PF_W),
        { .p_type=PT_GNU_STACK,.p_flags=PF_R|PF_W,.p_align=16 }
    };
    memcpy(result,&header,sizeof(header));
    memcpy(result+sizeof(header),segments,sizeof(segments));
    generate(result+start,size);
    memcpy(result+lib,services,sizeof(services));
    return lib+sizeof(services);
}

int main(void)
{
    available=fread(plan,1,sizeof(plan),stdin);
    require(feof(stdin) && !ferror(stdin) && available<sizeof(plan));
    unsigned n=image();
    return fwrite(result,1,n,stdout)==n && !fflush(stdout) ? 0 : 1;
}
