enum { VALUES, ANNOTATE, COUNT, SUM };
static uint64_t answer;

static inline int compare(uint32_t a, uint32_t b)
{
    return (a > b) - (a < b);
}

static int transform(uint32_t *value)
{
    uint32_t x = *value;
    /* RECOVERED OPERATIONS */
    *value = x;
    return 1;
}

static void record(const unsigned char *line, size_t len)
{
    if (len && line[len - 1] == '\r') --len;
    const unsigned char *pos = line, *end = line + len;
    for (unsigned field = 1; field != COLUMN; ++field) {
        pos = memchr(pos, '\t', end - pos);
        if (!pos) _exit(2);
        ++pos;
    }
    if (pos == end || *pos == '\t') _exit(2);
    uint32_t x = 0;
    while (pos < end && *pos != '\t') {
        unsigned digit = *pos++ - '0';
        if (digit > 9 || x > (UINT32_MAX - digit) / 10) _exit(2);
        x = x * 10 + digit;
    }
    if (!transform(&x)) return;
    if (OUTPUT == COUNT || OUTPUT == SUM) {
        uint32_t add = OUTPUT == COUNT ? 1 : x;
        if (answer > UINT64_MAX - add) _exit(2);
        answer += add;
        return;
    }
    decimal(x);
    if (OUTPUT == ANNOTATE) {
        put('\t');
        append(line, len);
    }
    put('\n');
}

static void process(void)
{
    records('\n');
    if (OUTPUT == COUNT || OUTPUT == SUM) {
        decimal(answer);
        put('\n');
    }
}
