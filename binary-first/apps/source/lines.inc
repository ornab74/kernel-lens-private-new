enum { RECORD_LIMIT = 1048576 };
static unsigned char buffer[RECORD_LIMIT + BLOCK];

static inline void put(unsigned char b)
{
    append(&b, 1);
}

static inline void decimal(uint64_t n)
{
    unsigned char digits[20];
    unsigned i = sizeof digits;
    do {
        digits[--i] = '0' + n % 10;
        n /= 10;
    } while (n);
    append(digits + i, sizeof digits - i);
}

static void record(const unsigned char *, size_t);
static void records(unsigned char delimiter)
{
    size_t left = 0;
    for (;;) {
        size_t n = fill(buffer + left);
        if (!n) {
            if (left) record(buffer, left);
            break;
        }
        const unsigned char *line = buffer, *p = buffer + left, *end = p + n;
        for (;;) {
            const unsigned char *sep = memchr(p, delimiter, end - p);
            if (!sep) break;
            if (sep - line > RECORD_LIMIT) _exit(2);
            record(line, sep - line);
            line = p = sep + 1;
        }
        left = end - line;
        if (left > RECORD_LIMIT) _exit(2);
        memmove(buffer, line, left);
    }
}
