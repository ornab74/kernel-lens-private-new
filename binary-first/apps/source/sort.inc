enum { CAPACITY = 1 << 21 };
static uint64_t keys[CAPACITY], scratch[CAPACITY];
static size_t used;
static const uint64_t bias = DESCENDING ? INT64_MAX : (UINT64_C(1) << 63);

static void record(const unsigned char *line, size_t n)
{
    if (n && line[n-1] == '\r') --n;
    if (SKIP_BLANK && !n) return;
    if (!n || used == CAPACITY) _exit(2);
    int negative = line[0] == '-';
    size_t i = negative || line[0] == '+';
    if (i == n) _exit(2);
    uint64_t value = 0, limit = (uint64_t)INT64_MAX + negative;
    for (; i < n; ++i) {
        unsigned digit = line[i] - '0';
        if (digit > 9 || value > (limit - digit) / 10) _exit(2);
        value = value * 10 + digit;
    }
    keys[used++] = (negative ? 0 - value : value) ^ bias;
}

static void process(void)
{
    records('\n');
    if (!used) return;
    uint64_t *from = keys, *to = scratch;
    for (unsigned shift = 0; shift < 64; shift += 8) {
        size_t next[256] = {0}, sum = 0;
        for (size_t i = 0; i < used; ++i)
            ++next[(from[i] >> shift) & 255];
        for (unsigned c = 0; c < 256; ++c) {
            size_t count = next[c];
            next[c] = sum;
            sum += count;
        }
        for (size_t i = 0; i < used; ++i) {
            uint64_t key = from[i];
            to[next[(key >> shift) & 255]++] = key;
        }
        uint64_t *tmp = to;
        to = from;
        from = tmp;
    }
    uint64_t position = 0;
    for (size_t i = 0; i < used; ++i) {
        if (UNIQUE && i && from[i-1] == from[i]) continue;
        if (NUMBERED) {
            decimal(++position);
            put('\t');
        }
        uint64_t value = from[i] ^ bias;
        if (value >> 63) {
            put('-');
            value = 0 - value;
        }
        decimal(value);
        put('\n');
    }
}
