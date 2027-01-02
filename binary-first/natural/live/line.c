/* SPDX-License-Identifier: GPL-2.0-only */
/* A call to read the next command is an output barrier, even with
 * multiple commands waiting in the same read buffer. */
I op_line(void)
{
    static int ended;
    flush_bytes();
    U32 b = cursor, end;
    for (;;) {
        while (cursor < filled && input[cursor] != 10) ++cursor;
        end = cursor;
        if (cursor < filled) {
            ++cursor;
            break;
        }
        if (ended) {
            if (b == end) return -1;
            break;
        }
        I got = kernel(0, 0, (I)(input+filled), INPUT+1-filled, 0, 0);
        if (got == -4) continue;
        if (got < 0) done(1);
        if (!got) ended = 1;
        filled += (U32)got;
        if (filled > INPUT) done(3);
    }
    if (end > b && input[end-1] == 13) --end;
    return intern(input+b, end-b);
}
