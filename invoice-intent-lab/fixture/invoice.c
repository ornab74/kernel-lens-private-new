/* Offline invoice regression fixture. The local driver supplies one known
 * family and pixel size per invocation, and an amount per input line.
 * stdout is one 200 by 40 alpha plane per amount, without separators.
 */
#include <stdlib.h>
#include <stdio.h>
#include <stdint.h>
#include <string.h>

#if defined(__has_include)
# if __has_include(<cairo/cairo.h>)
#  include <cairo/cairo.h>
# endif
#endif
#ifndef CAIRO_VERSION_MAJOR
/* Only the runtime library is required on Linux. These are the public
 * Cairo 1.x ABI declarations needed when headers are absent. */
typedef struct _cairo cairo_t;
typedef struct _cairo_surface cairo_surface_t;
typedef enum { CAIRO_FORMAT_ARGB32 = 0 } cairo_format_t;
typedef enum { CAIRO_FONT_SLANT_NORMAL = 0 } cairo_font_slant_t;
typedef enum { CAIRO_FONT_WEIGHT_NORMAL = 0 } cairo_font_weight_t;
typedef enum { CAIRO_STATUS_SUCCESS = 0 } cairo_status_t;
cairo_surface_t *cairo_image_surface_create(cairo_format_t, int, int);
unsigned char *cairo_image_surface_get_data(cairo_surface_t *);
int cairo_image_surface_get_stride(cairo_surface_t *);
void cairo_surface_flush(cairo_surface_t *);
cairo_status_t cairo_surface_status(cairo_surface_t *);
cairo_status_t cairo_surface_write_to_png(cairo_surface_t *, const char *);
void cairo_surface_destroy(cairo_surface_t *);
cairo_t *cairo_create(cairo_surface_t *);
void cairo_rectangle(cairo_t *, double, double, double, double);
void cairo_clip(cairo_t *);
void cairo_select_font_face(cairo_t *, const char *, cairo_font_slant_t, cairo_font_weight_t);
void cairo_set_font_size(cairo_t *, double);
void cairo_move_to(cairo_t *, double, double);
void cairo_show_text(cairo_t *, const char *);
cairo_status_t cairo_status(cairo_t *);
void cairo_destroy(cairo_t *);
#endif

enum { WIDTH = 200, HEIGHT = 40 };
#ifndef BOX
#error Set BOX to the width of the total column in pixels
#endif
_Static_assert(BOX > 0 && BOX <= WIDTH, "invalid width");

int main(int argc, char **argv) {
    if (argc != 3) return 2;
    const char *family = argv[1];
    int px = atoi(argv[2]);
    if (px < 12 || px > 26) return 2;
    char text[48];
    while (fgets(text, sizeof text, stdin)) {
        size_t n = strcspn(text, "\n");
        if (n < 1 || text[n] != '\n') return 2;
        text[n] = 0;
        cairo_surface_t *s = cairo_image_surface_create(CAIRO_FORMAT_ARGB32, WIDTH, HEIGHT);
        cairo_t *cr = cairo_create(s);
        cairo_rectangle(cr, 0, 0, BOX, HEIGHT);
        cairo_clip(cr);
        cairo_select_font_face(cr, family, CAIRO_FONT_SLANT_NORMAL, CAIRO_FONT_WEIGHT_NORMAL);
        cairo_set_font_size(cr, px);
        cairo_move_to(cr, 0, 29);
        cairo_show_text(cr, text);
        cairo_surface_flush(s);
        int ok = cairo_status(cr) == CAIRO_STATUS_SUCCESS &&
                 cairo_surface_status(s) == CAIRO_STATUS_SUCCESS;
        if (ok) {
            const unsigned char *pixels = cairo_image_surface_get_data(s);
            int stride = cairo_image_surface_get_stride(s);
            for (int y = 0; y < HEIGHT && ok; ++y) {
                const uint32_t *line = (const uint32_t *)(pixels + y * stride);
                unsigned char alpha[WIDTH];
                for (int x = 0; x < WIDTH; ++x) alpha[x] = line[x] >> 24;
                ok = fwrite(alpha, 1, WIDTH, stdout) == WIDTH;
            }
        }
        cairo_destroy(cr);
        cairo_surface_destroy(s);
        if (!ok) return 1;
    }
    return fflush(stdout) == 0 ? 0 : 1;
}
