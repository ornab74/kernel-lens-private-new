enum { IMAGE_LIMIT = 64 * 1024 * 1024 };
static unsigned char ppm[IMAGE_LIMIT + BLOCK], png[IMAGE_LIMIT + 131072];
static size_t cursor, size;
static uint32_t table[256];

static int space(unsigned char c)
{
    return c == ' ' || (c >= 9 && c <= 13);
}

static unsigned natural(void)
{
    while (cursor < size) {
        if (ppm[cursor] == '#') {
            while (cursor < size && ppm[cursor] != '\n') ++cursor;
        } else if (space(ppm[cursor])) {
            ++cursor;
        } else break;
    }
    unsigned value = 0;
    while (cursor < size && ppm[cursor] >= '0' && ppm[cursor] <= '9') {
        value = value * 10 + ppm[cursor++] - '0';
        if (value > 8192) _exit(2);
    }
    if (!value || cursor == size || !space(ppm[cursor++])) _exit(2);
    return value;
}

static void bigend(unsigned char *dst, uint32_t value)
{
    for (int j = 3; j >= 0; --j) {
        dst[j] = value & 255;
        value >>= 8;
    }
}

static void chunk_crc(size_t start, size_t end)
{
    uint32_t crc = UINT32_MAX;
    for (size_t j = start; j < end; j++)
        crc = (crc >> 8) ^ table[(crc ^ png[j]) & 255];
    bigend(png + end, ~crc);
}

static void process(void)
{
    for (;;) {
        size_t n = fill(ppm + size);
        if (!n) break;
        size += n;
        if (size > IMAGE_LIMIT) _exit(2);
    }
    if (size < 11 || memcmp(ppm, "P6", 2) || !space(ppm[2])) _exit(2);
    cursor = 3;
    unsigned width = natural();
    unsigned height = natural();
    if (natural() != 255 || size - cursor != (size_t)3 * width * height) _exit(2);

    for (unsigned i = 0; i < 256; ++i) {
        uint32_t crc = i;
        for (unsigned j = 0; j < 8; ++j)
            crc = (crc >> 1) ^ ((crc & 1) ? 0xedb88320U : 0);
        table[i] = crc;
    }
    memcpy(png, "\211PNG\r\n\032\n", 8);
    bigend(png + 8, 13);
    memcpy(png + 12, "IHDR", 4);
    bigend(png + 16, width);
    bigend(png + 20, height);
    png[24] = 8;
    png[25] = GRAY ? 0 : 2;
    chunk_crc(12, 29);
    memcpy(png + 37, "IDAT\x78\x01", 6);

    size_t at = 43;
    unsigned a = 1, b = 0;
    for (unsigned y = 0; y < height; ++y) {
        unsigned row_len = 1 + width * (GRAY ? 1 : 3);
        png[at++] = (y + 1 == height);
        png[at++] = row_len;
        png[at++] = row_len >> 8;
        png[at++] = ~row_len;
        png[at++] = (~row_len) >> 8;
        size_t start = at;
        png[at++] = 0;  /* PNG filter type 0 */
        unsigned sy = FLIP ? height - 1 - y : y;
        for (unsigned x = 0; x < width; ++x) {
            unsigned sx = MIRROR ? width - 1 - x : x;
            const unsigned char *pixel = ppm + cursor + 3 * (sy * width + sx);
            unsigned mask = INVERT ? 255 : 0;
            unsigned red = pixel[0] ^ mask, green = pixel[1] ^ mask, blue = pixel[2] ^ mask;
            if (GRAY) {
                png[at++] = (77 * red + 150 * green + 29 * blue + 128) >> 8;
            } else {
                png[at++] = red;
                png[at++] = green;
                png[at++] = blue;
            }
        }
        for (size_t i = start; i < at; ++i) {
            a = (a + png[i]) % 65521;
            b = (b + a) % 65521;
        }
    }
    bigend(png + at, (b << 16) | a);
    at += 4;
    bigend(png + 33, at - 41);
    chunk_crc(37, at);
    at += 4;
    memcpy(png + at, "\0\0\0\0IEND\xae\x42\x60\x82", 12);
    append(png, at + 12);
}
