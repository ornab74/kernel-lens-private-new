struct totals {
    uint64_t count, sum, low, high;
};
static struct totals buckets[600];

static int parse(const unsigned char *s, size_t n, unsigned *code, uint64_t *length)
{
    if (n && s[n-1] == '\r') --n;
    size_t pos = 0;
    while (pos < n && s[pos] != '"') ++pos;
    if (pos == n) return 0;
    ++pos;
    while (pos < n && s[pos] != '"') {
        if (s[pos] == '\\') ++pos;
        ++pos;
    }
    if (pos + 7 > n || s[pos+1] != ' ' || s[pos+5] != ' ') return 0;
    pos += 2;
    unsigned status = 0;
    for (unsigned i = 0; i < 3; ++i) {
        unsigned digit = s[pos++] - '0';
        if (digit > 9) return 0;
        status = status * 10 + digit;
    }
    if (status < 100 || status > 599) return 0;
    ++pos;
    uint64_t bytes = 0;
    if (s[pos] == '-') {
        ++pos;
    } else {
        if (s[pos] == ' ') return 0;
        while (pos < n && s[pos] != ' ') {
            unsigned digit = s[pos++] - '0';
            if (digit > 9) return 0;
            bytes = 10 * bytes + digit;
            if (bytes > UINT32_MAX) return 0;
        }
    }
    if (pos < n && s[pos] != ' ') return 0;
    *code = status;
    *length = bytes;
    return 1;
}

static void record(const unsigned char *line, size_t n)
{
    unsigned code;
    uint64_t length;
    if (!parse(line, n, &code, &length)) {
        if (!SKIP_BAD) _exit(2);
        return;
    }
    struct totals *t = &buckets[GROUP_CLASSES ? code / 100 : code];
    if (++t->count == 0 || length > UINT64_MAX - t->sum) _exit(2);
    t->sum += length;
    if (t->count == 1 || length < t->low) t->low = length;
    if (length > t->high) t->high = length;
}

static void field(uint64_t value)
{
    put(CSV ? ',' : '\t');
    decimal(value);
}

static void process(void)
{
    records('\n');
    for (unsigned i = 0; i < 600; ++i) {
        const struct totals *t = &buckets[i];
        if (!t->count) continue;
        decimal(i);
        field(t->count);
        field(t->sum);
        if (RANGES) {
            field(t->low);
            field(t->high);
        }
        put('\n');
    }
}
