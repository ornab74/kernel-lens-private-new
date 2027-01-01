static uint64_t masks[256], total;

static unsigned char fold(unsigned char c)
{
    return FOLD && c >= 'A' && c <= 'Z' ? c + 32 : c;
}

static void record(const unsigned char *line, size_t n)
{
    uint64_t state = 0;
    int matched = 0;
    for (size_t i = 0; i < n; ++i) {
        state = ((state << 1) | 1) & masks[line[i]];
        if (state & (UINT64_C(1) << (sizeof needle - 1))) {
            matched = 1;
            break;
        }
    }
    if (matched == INVERT) return;
    if (COUNT) {
        if (++total == 0) _exit(2);
    } else {
        append(line, n);
        put(NUL ? 0 : '\n');
    }
}

static void process(void)
{
    for (unsigned c = 0; c < 256; ++c)
        for (size_t i = 0; i < sizeof needle; ++i)
            if (fold(c) == fold(needle[i])) masks[c] |= UINT64_C(1) << i;
    records(NUL ? 0 : '\n');
    if (COUNT) {
        decimal(total);
        put('\n');
    }
}
