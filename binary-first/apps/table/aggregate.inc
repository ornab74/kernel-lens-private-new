enum { STATS, HISTOGRAM };
static uint64_t bins[65536], count, total;
static uint32_t minimum, maximum;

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
    if (OUTPUT == HISTOGRAM) {
        if (x >= 65536 || bins[x] == UINT64_MAX) _exit(2);
        ++bins[x];
    } else {
        if (count == UINT64_MAX || total > UINT64_MAX - x) _exit(2);
        if (!count || x < minimum) minimum = x;
        if (!count || x > maximum) maximum = x;
        total += x;
        ++count;
    }
}

static void process(void)
{
    records('\n');
    if (OUTPUT == HISTOGRAM) {
        for (unsigned x = 0; x < 65536; ++x) {
            if (!bins[x]) continue;
            decimal(x);
            put('\t');
            decimal(bins[x]);
            put('\n');
        }
    } else {
        decimal(count);
        put('\t');
        decimal(total);
        put('\t');
        if (count) decimal(minimum);
        else put('-');
        put('\t');
        if (count) decimal(maximum);
        else put('-');
        put('\n');
    }
}
