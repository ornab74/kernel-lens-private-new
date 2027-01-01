/* Start at state 0. Return -1 to suppress an output byte. */
int step(unsigned *state, unsigned char byte)
{
    switch (*state) {
    case 0:
        if (byte <= 8) { *state = 0; return byte; }
        if (byte <= 9) { *state = 1; return 32; }
        if (byte <= 31) { *state = 0; return byte; }
        if (byte <= 32) { *state = 1; return byte; }
        *state = 0; return byte;
    case 1:
        if (byte <= 8) { *state = 0; return byte; }
        if (byte <= 9) { *state = 1; return -1; }
        if (byte <= 31) { *state = 0; return byte; }
        if (byte <= 32) { *state = 1; return -1; }
        *state = 0; return byte;
    default: return -1;
    }
}
