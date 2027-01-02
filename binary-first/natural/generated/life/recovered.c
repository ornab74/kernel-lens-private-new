// SPDX-License-Identifier: GPL-2.0-only
/* Linux x86-64 support library. Only primitive operations, no program logic.
 * A separate copy in recovered C allows an ordinary compiler to build it. */
typedef unsigned char U8;
typedef unsigned int U32;
typedef unsigned long U64;
typedef long I;
enum { INPUT = 16<<20, OUTPUT = 32<<20, BLOCK = 65536, POOL = 80<<20,
       NAMES = 1<<21, SLOTS = 256, TABLES = 16, CELLS = 1<<21 };
#define STEPS 150000000
#define UNITS 800000000UL

extern long syscall(long, ...);
extern int *__errno_location(void);
static I kernel(I n, I a, I b, I c, I d, I e)
{
    I r = syscall(n, a, b, c, d, e);
    return r == -1 ? -(I)*__errno_location() : r;
}

static U8 input[INPUT+1], output[BLOCK], pool[POOL];
static U32 starts[NAMES], lengths[NAMES], names[NAMES*2];
static I slots[SLOTS+16], tables[TABLES][CELLS];
static U32 used, count, cursor, filled, written, pending;
static U64 units;
static const U8 digits[10] = "0123456789";

static __attribute__((noreturn)) void done(I status)
{
    kernel(60, status, 0, 0, 0, 0);
    for (;;) {}
}

void op_invalid(void) { done(2); }
void op_limit(void) { done(3); }

static void charge(U64 amount)
{
    if (amount > units) done(3);
    units -= amount;
}

/* Load seccomp before consuming stdin. Deny everything except reading
 * descriptor 0, writing descriptor 1 and exiting. No inherited path access. */
static void restrict_io(void)
{
    struct rule { unsigned short op; U8 yes, no; U32 k; };
    static const struct rule rules[] = {
        {32,0,0,4}, {21,1,0,0xc000003e}, {6,0,0,0x80000000},
        {32,0,0,0}, {21,4,0,0}, {21,5,0,1}, {21,6,0,60}, {21,5,0,231},
        {6,0,0,0x50001}, {32,0,0,16}, {21,2,3,0}, {32,0,0,16},
        {21,0,1,1}, {6,0,0,0x7fff0000}, {6,0,0,0x50001}
    };
    struct { unsigned short length; const struct rule *p; } program = {15, rules};
    if (kernel(157,38,1,0,0,0) || kernel(317,1,0,(I)&program,0,0) ||
        kernel(39,0,0,0,0,0) != -1) done(4);
}

static void flush_bytes(void)
{
    U32 p = 0;
    while (p < pending) {
        I n = kernel(1, 1, (I)(output+p), pending-p, 0, 0);
        if (n == -4) continue;
        if (n <= 0) done(1);
        p += (U32)n;
    }
    pending = 0;
}

void op_stop(void) { flush_bytes(); done(0); }

void op_put(I x)
{
    if ((U64)x > 255) done(2);
    if (written == OUTPUT) done(3);
    ++written;
    output[pending++] = (U8)x;
    if (pending == BLOCK) flush_bytes();
}
void op_nl(void) { op_put(10); }

static const U8 *string_data(I id)
{
    if ((U64)id >= count) done(2);
    return pool+starts[id];
}

static int same(const U8 *a, const U8 *b, U32 n)
{
    for (U32 i = 0; i < n; i++) if (a[i] != b[i]) return 0;
    return 1;
}

static I intern(const U8 *p, U32 n)
{
    if (!n) return 0;
    charge(n);
    U32 key = 2166136261u;
    for (U32 i = 0; i < n; ++i) key = (key ^ p[i])*16777619u;
    const U32 mask = 2*NAMES-1;
    U32 k = key & mask;
    while (names[k]) {
        U32 j = names[k];
        charge(1);
        if (lengths[j] == n) {
            charge(n);
            if (same(pool+starts[j], p, n)) return j;
        }
        k = (k+1)&mask;
    }
    if (n > POOL-used || count == NAMES) done(3);
    U32 id = count++;
    names[k] = id;
    starts[id] = used;
    lengths[id] = n;
    if (p != pool+used) {
        for (U32 i = 0; i < n; ++i) pool[used+i] = p[i];
    }
    used += n;
    return id;
}

static U32 word32(const U8 *p)
{
    return p[0] | ((U32)p[1]<<8) | ((U32)p[2]<<16) | ((U32)p[3]<<24);
}

/* Literal list has already been checked by the independent ELF reader. */
I *op_start(const U8 *data)
{
    restrict_io();
    units = UNITS;
    count = 1;
    U32 n = word32(data);
    data += 4;
    for (U32 i = 1; i <= n; ++i) {
        U32 z = word32(data);
        data += 4;
        if (intern(data, z) != i) done(2);
        data += z;
    }
    for (;;) {
        I got = kernel(0, 0, (I)(input+filled), INPUT+1-filled, 0, 0);
        if (got == -4) continue;
        if (got < 0) done(1);
        if (!got) break;
        filled += (U32)got;
        if (filled > INPUT) done(3);
    }
    return slots;
}

I op_load(I table, I index)
{
    if ((U64)table >= TABLES || (U64)index >= CELLS) done(2);
    return tables[table][index];
}
void op_store(I table, I index, I value)
{
    if ((U64)table >= TABLES || (U64)index >= CELLS) done(2);
    tables[table][index] = value;
}
I op_div(I a, I b)
{
    if (!b) done(2);
    if ((U64)a == (1UL<<63) && b == -1) return a;
    return a / b;
}
I op_mod(I a, I b)
{
    if (!b) done(2);
    if ((U64)a == (1UL<<63) && b == -1) return 0;
    return a % b;
}

static int space(U8 c) { return c == 32 || (c >= 9 && c <= 13); }
I op_size(void) { return filled; }
I op_byte(I i) { return (U64)i >= filled ? -1 : input[i]; }
I op_line(void)
{
    if (cursor == filled) return -1;
    U32 b = cursor;
    while (cursor < filled && input[cursor] != 10) ++cursor;
    U32 end = cursor;
    if (cursor < filled) ++cursor;
    if (end > b && input[end-1] == 13) --end;
    return intern(input+b, end-b);
}
I op_token(void)
{
    while (cursor < filled && space(input[cursor])) ++cursor;
    if (cursor == filled) return -1;
    U32 b = cursor;
    while (cursor < filled && !space(input[cursor])) ++cursor;
    return intern(input+b, cursor-b);
}

I op_len(I s)
{
    string_data(s);
    return lengths[s];
}
I op_char(I s, I i)
{
    const U8 *p = string_data(s);
    return (U64)i < lengths[s] ? p[i] : -1;
}
I op_slice(I s, I first, I n)
{
    const U8 *p = string_data(s);
    if (first < 0 || n < 0) done(2);
    if (first >= lengths[s]) return 0;
    if (n > lengths[s]-first) n = lengths[s]-first;
    return intern(p+first, (U32)n);
}
I op_cmp(I a, I b)
{
    const U8 *x = string_data(a), *y = string_data(b);
    U32 na = lengths[a], nb = lengths[b], n = na < nb ? na : nb;
    charge(n);
    for (U32 i = 0; i < n; ++i) if (x[i] != y[i]) return x[i] < y[i] ? -1 : 1;
    return (na>nb) - (na<nb);
}
I op_find(I s, I t, I i)
{
    const U8 *x = string_data(s), *y = string_data(t);
    if (i < 0) done(2);
    if (lengths[s] < lengths[t]) return -1;
    I last = lengths[s] - lengths[t];
    if (!lengths[t]) return i <= last ? i : -1;
    for (; i <= last; ++i) {
        charge(1);
        if (x[i] == y[0]) {
            charge(lengths[t]);
            if (same(x+i, y, lengths[t])) return i;
        }
    }
    return -1;
}

static I parts(I s, I separator, I index, int total)
{
    const U8 *p = string_data(s), *sep = string_data(separator);
    U32 n = lengths[s], m = lengths[separator], pos = 0;
    if (m > 1) done(2);
    if (!total && index < 0) return -1;
    I k = 0;
    for (;;) {
        if (!m) {
            while (pos < n && space(p[pos])) ++pos;
            if (pos == n) break;
        }
        U32 start = pos;
        while (pos < n && (m ? p[pos] != *sep : !space(p[pos]))) ++pos;
        if (!total && k == index) {
            charge(pos+1);
            return intern(p+start, pos-start);
        }
        ++k;
        if (pos == n) break;
        ++pos;
    }
    charge(n+1);
    return total ? k : -1;
}
I op_part(I s, I separator, I index) { return parts(s, separator, index, 0); }
I op_fields(I s, I separator) { return parts(s, separator, 0, 1); }

I op_lower(I s)
{
    const U8 *p = string_data(s);
    U32 n = lengths[s];
    if (n > POOL-used) done(3);
    for (U32 i = 0; i < n; ++i)
        pool[used+i] = (U8)(p[i] >= 'A' && p[i] <= 'Z' ? p[i]+32 : p[i]);
    return intern(pool+used, n);
}
I op_trim(I s)
{
    const U8 *p = string_data(s);
    U32 first = 0, n = lengths[s];
    charge(n);
    while (first < n && space(p[first])) ++first;
    while (first < n && space(p[n-1])) --n;
    return intern(p+first, n-first);
}
I op_cat(I a, I b)
{
    const U8 *x = string_data(a), *y = string_data(b);
    U32 na = lengths[a], nb = lengths[b];
    if (na+nb > POOL-used) done(3);
    for (U32 i = 0; i < na; ++i) pool[used+i] = x[i];
    for (U32 i = 0; i < nb; ++i) pool[used+na+i] = y[i];
    return intern(pool+used, na+nb);
}

static int decimal(I s, I *answer)
{
    const U8 *p = string_data(s);
    U32 n = lengths[s];
    if (n == 0) return 0;
    charge(n);
    int negative = p[0] == '-';
    U32 i = (negative || p[0] == '+');
    if (i == n) return 0;
    U64 x = 0, bound = (1UL<<63)-1+(U64)negative;
    for (; i < n; ++i) {
        U32 d = p[i]-'0';
        if (d > 9 || x > (bound-d)/10) return 0;
        x = x * 10+d;
    }
    *answer = (I)(negative ? 0UL-x : x);
    return 1;
}
I op_isint(I s)
{
    I x;
    return decimal(s, &x);
}
I op_int(I s)
{
    I x;
    if (!decimal(s, &x)) done(2);
    return x;
}
static U32 format_number(I x, U8 *end)
{
    U8 *p = end;
    U64 a = x < 0 ? 0UL-(U64)x : (U64)x;
    do {
        *--p = digits[a%10];
        a /= 10;
    } while (a);
    if (x < 0) *--p = '-';
    return (U32)(end-p);
}
I op_str(I x)
{
    U8 buf[24];
    U32 n = format_number(x, buf+24);
    return intern(buf+24-n, n);
}
void op_print(I x)
{
    U8 buf[24];
    U32 n = format_number(x, buf+24);
    for (U32 i = 24-n; i < 24; ++i) op_put(buf[i]);
}
void op_emit(I s)
{
    const U8 *p = string_data(s);
    for (U32 i = 0; i < lengths[s]; ++i) op_put(p[i]);
}

/* Application lifted from SHA-256 8db6d4eb16bedac5c0435828a388e862b316ec8c29a1110403368fb5cd8958a8. */
static const U8 literals[] = {
    3, 0, 0, 0,
    /* Text 1 = " " */
    1, 0, 0, 0, 32,
    /* Text 2 = "#" */
    1, 0, 0, 0, 35,
    /* Text 3 = "." */
    1, 0, 0, 0, 46,
};

int main(void)
{
    I v[256] = {0};
    (void)v;
    U32 remaining = 150000000u;
    op_start(literals);
    v[0] = 0L;
    v[1] = 0L;
    v[2] = op_line();
    if (remaining-- == 0) op_limit();
    if (v[2] != -1L) goto step_5;
    op_stop();
step_5:
    v[3] = op_part(v[2], 1L /* text 1 */, 0L);
    v[0] = op_int(v[3]);
    v[3] = op_part(v[2], 1L /* text 1 */, 1L);
    v[1] = op_int(v[3]);
    v[3] = (I)((U64)v[0] * (U64)v[1]);
    v[4] = op_load(0L /* table 0 */, v[3]);
    v[3] = (I)((U64)v[0] * (U64)v[1]);
    v[5] = op_load(0L /* table 0 */, v[3]);
    v[6] = 0L;
step_14:
    if (remaining-- == 0) op_limit();
    if (v[6] >= v[0]) goto step_33;
    v[2] = op_line();
    if (remaining-- == 0) op_limit();
    if (v[2] != -1L) goto step_18;
    op_invalid();
step_18:
    v[7] = 0L;
step_19:
    if (remaining-- == 0) op_limit();
    if (v[7] >= v[1]) goto step_31;
    v[3] = op_char(v[2], v[7]);
    if (remaining-- == 0) op_limit();
    if (v[3] != 35L) goto step_26;
    v[3] = (I)((U64)v[6] * (U64)v[1]);
    v[8] = (I)((U64)v[3] + (U64)v[7]);
    op_store(1L /* table 1 */, v[8], 1L);
    if (remaining-- == 0) op_limit();
    goto step_29;
step_26:
    v[3] = (I)((U64)v[6] * (U64)v[1]);
    v[8] = (I)((U64)v[3] + (U64)v[7]);
    op_store(1L /* table 1 */, v[8], 0L);
step_29:
    v[7] = (I)((U64)v[7] + (U64)1L);
    if (remaining-- == 0) op_limit();
    goto step_19;
step_31:
    v[6] = (I)((U64)v[6] + (U64)1L);
    if (remaining-- == 0) op_limit();
    goto step_14;
step_33:
    v[6] = 0L;
step_34:
    if (remaining-- == 0) op_limit();
    if (v[6] >= v[0]) goto step_78;
    v[7] = 0L;
step_36:
    if (remaining-- == 0) op_limit();
    if (v[7] >= v[1]) goto step_76;
    v[3] = (I)((U64)v[6] * (U64)v[1]);
    v[9] = (I)((U64)v[3] + (U64)v[7]);
    v[10] = 0L;
    v[11] = -1L;
step_41:
    if (remaining-- == 0) op_limit();
    if (v[11] > 1L) goto step_62;
    v[12] = -1L;
step_43:
    if (remaining-- == 0) op_limit();
    if (v[12] > 1L) goto step_60;
    if (remaining-- == 0) op_limit();
    if (v[11] != 0L) goto step_48;
    if (remaining-- == 0) op_limit();
    if (v[12] != 0L) goto step_48;
    v[12] = (I)((U64)v[12] + (U64)1L);
    if (remaining-- == 0) op_limit();
    goto step_43;
step_48:
    v[13] = (I)((U64)v[6] + (U64)v[11]);
    v[14] = (I)((U64)v[7] + (U64)v[12]);
    if (remaining-- == 0) op_limit();
    if (v[13] < 0L) goto step_58;
    if (remaining-- == 0) op_limit();
    if (v[13] >= v[0]) goto step_58;
    if (remaining-- == 0) op_limit();
    if (v[14] < 0L) goto step_58;
    if (remaining-- == 0) op_limit();
    if (v[14] >= v[1]) goto step_58;
    v[3] = (I)((U64)v[13] * (U64)v[1]);
    v[8] = (I)((U64)v[3] + (U64)v[14]);
    v[15] = op_load(1L /* table 1 */, v[8]);
    v[10] = (I)((U64)v[10] + (U64)v[15]);
step_58:
    v[12] = (I)((U64)v[12] + (U64)1L);
    if (remaining-- == 0) op_limit();
    goto step_43;
step_60:
    v[11] = (I)((U64)v[11] + (U64)1L);
    if (remaining-- == 0) op_limit();
    goto step_41;
step_62:
    v[3] = op_load(1L /* table 1 */, v[9]);
    if (remaining-- == 0) op_limit();
    if (v[3] != 1L) goto step_70;
    if (remaining-- == 0) op_limit();
    if (v[10] == 2L) goto step_66;
    if (remaining-- == 0) op_limit();
    if (v[10] != 3L) goto step_68;
step_66:
    op_store(2L /* table 2 */, v[9], 1L);
    if (remaining-- == 0) op_limit();
    goto step_69;
step_68:
    op_store(2L /* table 2 */, v[9], 0L);
step_69:
    if (remaining-- == 0) op_limit();
    goto step_74;
step_70:
    if (remaining-- == 0) op_limit();
    if (v[10] != 3L) goto step_73;
    op_store(2L /* table 2 */, v[9], 1L);
    if (remaining-- == 0) op_limit();
    goto step_74;
step_73:
    op_store(2L /* table 2 */, v[9], 0L);
step_74:
    v[7] = (I)((U64)v[7] + (U64)1L);
    if (remaining-- == 0) op_limit();
    goto step_36;
step_76:
    v[6] = (I)((U64)v[6] + (U64)1L);
    if (remaining-- == 0) op_limit();
    goto step_34;
step_78:
    v[6] = 0L;
step_79:
    if (remaining-- == 0) op_limit();
    if (v[6] >= v[0]) goto step_94;
    v[7] = 0L;
step_81:
    if (remaining-- == 0) op_limit();
    if (v[7] >= v[1]) goto step_91;
    v[3] = (I)((U64)v[6] * (U64)v[1]);
    v[9] = (I)((U64)v[3] + (U64)v[7]);
    v[3] = op_load(2L /* table 2 */, v[9]);
    if (remaining-- == 0) op_limit();
    if (v[3] != 1L) goto step_88;
    op_emit(2L /* text 2 */);
    if (remaining-- == 0) op_limit();
    goto step_89;
step_88:
    op_emit(3L /* text 3 */);
step_89:
    v[7] = (I)((U64)v[7] + (U64)1L);
    if (remaining-- == 0) op_limit();
    goto step_81;
step_91:
    op_nl();
    v[6] = (I)((U64)v[6] + (U64)1L);
    if (remaining-- == 0) op_limit();
    goto step_79;
step_94:
    op_stop();
    op_stop();
    return 0;
}
