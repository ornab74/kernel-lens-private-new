// SPDX-License-Identifier: GPL-2.0-only
/* Reuse the exported interval predictor. LIV1 is a distinct, line-only target. */
#define main batch_entry_unused
#include "../portable/emit.c"
#undef main

int main(void)
{
    available = fread(plan,1,sizeof(plan),stdin);
    require(feof(stdin) && !ferror(stdin) && available<sizeof(plan));
    require(available>=8 && !memcmp(plan,"LIV1",4));
    memcpy(plan,"ACT1",4);
    unsigned n=image(), reads_line=0;
    for (unsigned i=0; i<count; i++) {
        const struct action *op=program[i].action;
        require(op!=selector+OP_BYTE && op!=selector+OP_SIZE && op!=selector+OP_TOKEN);
        reads_line |= op==selector+OP_LINE;
    }
    require(reads_line);
    return fwrite(result,1,n,stdout)==n && !fflush(stdout) ? 0 : 1;
}
