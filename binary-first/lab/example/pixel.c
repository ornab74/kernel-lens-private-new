unsigned char pixel(unsigned char x)
{
    x = x > 127u ? 255u : x * 2u;
    x = x > 127u ? 255u : x * 2u;
    x = x > 247u ? 255u : x + 8u;
    x = x / 2u;
    return x;
}
