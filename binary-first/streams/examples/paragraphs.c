/* Start at state 0. Return -1 to suppress an output byte. */
int step(unsigned *state, unsigned char byte)
{
    switch (*state) {
    case 0:
        if (byte <= 9) { *state = 0; return byte; }
        if (byte <= 10) { *state = 1; return byte; }
        if (byte <= 12) { *state = 0; return byte; }
        if (byte <= 13) { *state = 2; return 10; }
        *state = 0; return byte;
    case 1:
        if (byte <= 9) { *state = 0; return byte; }
        if (byte <= 10) { *state = 3; return byte; }
        if (byte <= 12) { *state = 0; return byte; }
        if (byte <= 13) { *state = 3; return 10; }
        *state = 0; return byte;
    case 2:
        if (byte <= 9) { *state = 0; return byte; }
        if (byte <= 10) { *state = 1; return -1; }
        if (byte <= 12) { *state = 0; return byte; }
        if (byte <= 13) { *state = 3; return 10; }
        *state = 0; return byte;
    case 3:
        if (byte <= 9) { *state = 0; return byte; }
        if (byte <= 10) { *state = 3; return -1; }
        if (byte <= 12) { *state = 0; return byte; }
        if (byte <= 13) { *state = 3; return -1; }
        *state = 0; return byte;
    default: return -1;
    }
}
