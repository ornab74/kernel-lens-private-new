unsigned char pixel(unsigned char x)
{
    x = x / 2u;
    x = x > 218u ? 255u : x + 37u;
    x = 255u - x;
    return x;
}
