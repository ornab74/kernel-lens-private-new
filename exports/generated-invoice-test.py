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
SPEC = json.loads('{"property":"full invoice total at the fixed origin, exact 200x40 alpha image","amount":"$3,260.55","profile":{"family":"DejaVu Serif","px":24},"font_sha256":"8cb29f7db250ebb2551a6ce2c1e0bfd5a0eb520e9e233370db0493e82e1f36f7","cairo":"1.18.4","expected_alpha_sha256":"c2dcc5c9cac8d6ed1ca1abf244285adbc28ee45a8ce372a64030bfde7267eca4","expected_zlib_base64":"eNrtWGtMFFcU3gV8IRErUFh81PhObSqBLNEKYljbaBSLD6hQ27RYWiM/rKJU0fh+xGgVNUQTHyHRakGDmmgi1FfTRGLJJqySsEQhgWIRirDdXdidVfyce++M3sFZE5MhqJnvx577nTkzuV/uveecuwaDDh06dOjQoUPH24RwRMnDgXMKq5xP2m6t6K+ICP62tFFw2fZEv/CYT9Z72quL0qUv7K/zNp+NUX42BjLCVWiv6DDJwxK05CVNzb6Pv0O4gImtsC6NtxxHR7Lk2dFdnBKXUg47e97clRufWS8s7qHDLSFMhWqNIbtqvOiyHkkyEnZemEyMqR3buZgEVAYRuw+OD6ljPVYTE2SlOvrXIk00H7k8E5U6hr6GaoxhNc8KUpFa0I0NhO49wdyXcF2hYyHT/BS5xI71WtmDeLoCObBRth8lfabjAE7R87EKW3j3OZzh2Oh90laoRxF76Wc+uBJbqU2CENpXOh5gBdUR5OJ1hLdjtnp0ITEPMY1fUmA+HYQAqX2lo12cGc1Xlo9lV0BkWo37J7XgAV5kimY4EJ3x5/8e+156WhKBKez5Y2xUTDyrvLGzoThZlWqMSviWRbzMuyLmiZnxyhjV4MX4p59oZgGlznXTZp3GvyQrZALD2XM7jip0dGyYbs5pQqFRhWqMJeKsm/AZn8BiZqxp6lqnEmuswDxi08V3LGRwDLWirh8B6fhU4TcufNwfE4gZ8R/WqlCt8YODlKZ7y/spKkqddHQVyMVBar8D/qKD6G5k8DpsCh0y8uAY5J9qhg9yrUTJ3VG882sIpp6Bs5+eD5DXcDdz1eKE/30lYwqQ7J9qWs8PtQJ3eFck8E2PqKTOqwPY6AvIefcmyv2fcxlhwPf+qbb9VZQdmMQfBSBPGZToLhsoDUeAlUOio4zLu4OVeffl5xUTD+8VHZtjWZ/4FV3t8fZY5g4FlitluK6RXT1kJCuHBfxGkuvgDPj4Onh27ot+0fIq1RiOrUxHIl2PT1jfZDB8CcTyYdNdN+jhXNNGfrejSj7nKbQvYfRXqS8xBVPjPsne/QXOQa9SrXU0DKY6tuGegehojaS5txq3iA0EEpiMm2xuTEfoIywg9igqjKxPXCSakU4P3ZrLnj2i597tnSwl2nwVqjFaYEtPgGWbzxFHcrwPLWstcVl23KWlMQqIEM2nTnhYyy20sf6wozPfPLMItmipb+9cbc6oE9Iouwgqy9AMR36yOechjgeoUI0xNPtCgwCh7shoSqNWXm7w+prLstk9agFuSwVDBtNhMB164HVWrJI3SMQB8R71u3SPmtN2J5Rdvorve4TGks/lu5iC9u59sAduqCagd+Beq8ROHDa8BzoCSzcZ3yUdwVtC9D9bdOjQoUPHG+A5jSI8DQ==","observed":[120.0,574.1725490196078],"target":[120.0,571.1],"seed":[512,23,48,0],"source_sha256":"af0201a9669598819a3990469bffd531f0fee979b14d5333e7bcb6d19805aa1e"}')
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
