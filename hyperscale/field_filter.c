/* Two coupled channels with a separate saturating output. */
#include <stdio.h>

int main(void)
{
    for (int u = -50; u < 50; ++u) {
        for (int v = -50; v < 50; ++v) {
            double left = 0, right = 0;
            for (int i = 0; i < 96; ++i) {
                double previous_left = left;
#ifdef REVISED
                left = u + 0.5 * right;
                right = v - 0.25 * previous_left;
#else
                left = u + 0.25 * right;
                right = v + 0.5 * previous_left;
#endif
            }
            double difference = left - right;
            double clipped = difference > 32 ? 32 : difference < -32 ? -32 : difference;
            printf("%d %d %a %a\n", u, v, difference, clipped);
        }
    }
    return 0;
}
