unsigned char pixel(unsigned char x)
{
    x = x / 2u;
    x = x > 218u ? 255u : x + 37u;
    x = 255u - x;
    return x;
}

/* GCC vector operations on x86-64 with SSE2. */
typedef unsigned char bytes16 __attribute__((vector_size(16)));
typedef char packed __attribute__((vector_size(16)));
typedef unsigned short words8 __attribute__((vector_size(16)));
#define SPLAT(n) ((bytes16){n,n,n,n,n,n,n,n,n,n,n,n,n,n,n,n})

void sixteen(unsigned char *p)
{
    bytes16 x;
    __builtin_memcpy(&x, p, 16);
    x = (bytes16)(((words8)(x & SPLAT(254))) >> 1);
    x = (bytes16)__builtin_ia32_paddusb128((packed)x, (packed)SPLAT(37));
    x = ~x;
    __builtin_memcpy(p, &x, 16);
}
