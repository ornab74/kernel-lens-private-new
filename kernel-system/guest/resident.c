// SPDX-License-Identifier: GPL-2.0-only
/* A quiet process with no anonymous pages shared with the Python sampler. */
#include <unistd.h>
static volatile unsigned char region[5 * 1024 * 1024];
int main(void)
{
        char done;
        for (unsigned long i = 0; i < sizeof(region); i += 4096)
                region[i] = 71;
        if (write(1, "r", 1) != 1 || read(0, &done, 1) != 1)
                return 1;
        for (unsigned long i = 0; i < sizeof(region); i += 4096)
                if (region[i] != 71)
                        return 2;
        return 0;
}
