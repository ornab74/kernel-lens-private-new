"""One generated regression test for the bundled invoice example.

Run with Python 3 and a local Linux C compiler, Cairo and the named font.
The default checks the illustrative revision. Use the argument 'draft'
to see the recorded layout regression. This file has no Python dependencies
outside the standard library. A different font or Cairo version blocks replay.
"""
import argparse
import base64
import ctypes
import hashlib
import json
from pathlib import Path
import os
import subprocess
import tempfile
import unittest
import zlib

# All model-generated content is data. The harness is fixed.
SPEC = json.loads('{"property":"full invoice total at the fixed origin, exact 200x40 alpha image","amount":"$8,362.01","profile":{"family":"DejaVu Serif","px":24},"font_sha256":"8cb29f7db250ebb2551a6ce2c1e0bfd5a0eb520e9e233370db0493e82e1f36f7","cairo":"1.18.4","expected_alpha_sha256":"ede1b2062eaf7bc37cf1aad2bd48715aa1183c2150abf82672a320294ba80df4","expected_zlib_base64":"eNrtWG1MU1cYvpXPARmwjUFhTufmILpMIqFDB7LYZpFEHCiwwdSYOaZxWZwWjftGHVuMDBmL0UWnLPuUCXPJTMRsotkyRNKkFRNKRkmYbgXCammBfkD77J5zbttbvH/24zZzuc+f96PvPT1P73k/TjlOgQIFChQoUKDgv4QHkBEy1p0fnbF36+PDIuJLjhodM+OXd8QGPPmnhly2G61VRE/Y3PGHx2k6lHnHwk0Wt/Wb3NAyh2aNsvJQB/XjGNlWsKEHpvvFEW0Y3VtcUPs7riUxx/u+M6V5pRdh5vXsMRg2arQncXt1+LrZ1mm9pmbIUyHYhQOAbDzu/aDfjWnDsWIVsSowk8OL2AF8Jg4661lKhNqGg9R+A7uJiDYQHoXojSZWI+wPih/iF6nkxQKnK5uYUS2+M5/LxuO+fn9zGcqafXiLmO24QN174FSJog4LrH7Az0Q86jYwW1NBeaxnv8gs9OKlX4WJyia0EZFiLeepysXjCL6g+bEL9cS8ik+puxJIlIj+Dl+zh14XORc2CmdwCK3i4F7sp7IYnmRexKRyMvIYxA7KI9pZzzZ6jrpfw4hUItmwhsg/sUJ6raPiNw2so0oSUCb45ONh47+b1ivtEmKWYyKNyCt4Z27kvPTK/sltRMsCMquvTLjMh8PyIc6NGpFZBCxj2t94W3YevfBuTRPV3Qb/1fy4RSd9TTFzAtcCOL+Iqjqgw7Fvhe5L/LVUFFGBm+KHaoAspplxXHYeL/Dbu4WVIUfBNd5j3Rx7R13LXVV3a3ofUav4CC1RTmAgtHNVN9aKH3gFEPLGiK9k58G9bOd3hb7tbEMxDTPGTU+tb0ffEqn8sNDU3QL8Qu1MH6qDH+rxMSfNwxQJHlyq3kCYXH+YGK0wUEItsKZIxL4Ij5q+ww+ZLWoza2bPzguLjey5Yv28ZQzoIY3BL/SCVD92SkSmA5s47lkE6m4XLgqfFE9diAuPjWyeC/NVhhngG3k18Djz3cRpiUgVsJfjHkKg4XWhU9j0ZGf83A4bqLuJkai77y1nc+LzwGrKY3GAx4lQ0GLzcqYkA9tpw2sOPzFFzp/uIbVgvlQfXAVvsuw87PsZjyL6PpZB8lw9wcYpjnsOIIwOCtvh87yUyKedlwgNrm6cutUJwlzCoj5ic4nMPIYTKY8D6CNmTzDPJ0iPiwIKKY+xdFp7b+AyfS0jKGfDcbeK0uhiO2c8tvpHsoQ5cQMv5jtcOfLzGIWpqhDaA157HjEfscC4UVPWDmcJMTMA0t4f82J0jzbvJTOus46puT31Zv4zrTCRK8eTDrgmKTyUxznQ/ZO5fWp3frXFU8m+Kkena8OgTrdSDh4ptd8Pe+CxHFvI7KS6X22zDlPjAo6NKb9RmbHzx2G319pZG2iP6pZBt6N7Fz1NWxAE5VEy3iPkQ9oR/h71bW7wasMwGJH7YBguBSvNXXevFaMBn3D/Ax5RHe+q7iYeCfVJyp8tChQoUKDgX+AfOtk/Zg==","observed":[118.0,577.5333333333333],"target":[118.0,574.2980392156862],"seed":[512,23,0,0],"source_sha256":"af0201a9669598819a3990469bffd531f0fee979b14d5333e7bcb6d19805aa1e"}')
VARIANT = "revision"
SOURCE = r'''/* Offline invoice regression fixture. The local driver supplies one known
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
'''


def sha(b):
    return hashlib.sha256(b).hexdigest()


def checked(*args, payload=None):
    return subprocess.run(args, check=True, input=payload,
                          stdout=subprocess.PIPE, timeout=60).stdout


class InvoiceTotal(unittest.TestCase):
    def test_complete_total(self):
        profile = SPEC["profile"]
        family, px = profile["family"], profile["px"]
        expected = zlib.decompress(base64.b64decode(SPEC["expected_zlib_base64"], validate=True))
        self.assertEqual(sha(expected), SPEC["expected_alpha_sha256"])
        self.assertEqual(len(expected), 8000)
        self.assertEqual(sha(SOURCE.encode()), SPEC["source_sha256"])
        self.assertRegex(SPEC["amount"], r"^\$[1-9],[0-9]{3}\.[0-9]{2}\Z")
        cairo = ctypes.CDLL("libcairo.so.2")
        cairo.cairo_version_string.restype = ctypes.c_char_p
        self.assertEqual(cairo.cairo_version_string().decode(), SPEC["cairo"], "Cairo scope differs")
        names, path = checked("fc-match", "-f", "%{family}\n%{file}", family).decode().splitlines()
        self.assertIn(family, names.split(","))
        self.assertEqual(sha(Path(path).read_bytes()), SPEC["font_sha256"], "Font scope differs")
        with tempfile.TemporaryDirectory() as d:
            source, exe = Path(d) / "invoice.c", Path(d) / "invoice"
            source.write_text(SOURCE, encoding="utf-8")
            width = {"draft": 112, "revision": 128}[VARIANT]
            checked("cc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                    f"-DBOX={width}", str(source), "-o", str(exe), "-l:libcairo.so.2")
            actual = checked(str(exe), family, str(px), payload=(SPEC["amount"] + "\n").encode())
        self.assertEqual(len(actual), 8000)
        delta = sum(a != b for a, b in zip(actual, expected))
        print(f"{VARIANT}  {family} {px}px  {SPEC['amount']}  {delta} changed alpha pixels", flush=True)
        self.assertEqual(delta, 0, "The frozen full label differs from this version")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", choices=("draft", "revision"), nargs="?", default="revision")
    VARIANT = parser.parse_args().version
    with tempfile.TemporaryDirectory() as cache:
        os.environ.setdefault("XDG_CACHE_HOME", cache)
        unittest.main(argv=["invoice_test"], verbosity=2)
