"""An independent full-label reference, plus a runner for the bundled fixture.

The specification fixes the typeface, size, text origin and rasterizer. The
reference renders a larger surface with no total-column clip. It does not call
the application or read the revised image. Only the local invoice.c can run as
the application under test. All money strings pass the strict grammar first.
"""
from pathlib import Path
import ctypes as ct
import hashlib
import subprocess

import numpy as np
from generator import ROOT, INPUT, load, digits


def digest(b):
    return hashlib.sha256(b).hexdigest()


def call(*args, payload=None):
    return subprocess.run(args, input=payload, stdout=subprocess.PIPE, check=True,
                          timeout=60).stdout


def runtime():
    lib = ct.CDLL('libcairo.so.2')
    ptr, i, s, d, void = ct.c_void_p, ct.c_int, ct.c_char_p, ct.c_double, None
    signatures = dict(
        cairo_version_string=(s,),
        cairo_image_surface_create=(ptr, i, i, i),
        cairo_surface_status=(i, ptr),
        cairo_surface_flush=(void, ptr),
        cairo_image_surface_get_data=(ptr, ptr),
        cairo_image_surface_get_stride=(i, ptr),
        cairo_create=(ptr, ptr),
        cairo_status=(i, ptr),
        cairo_select_font_face=(void, ptr, s, i, i),
        cairo_set_font_size=(void, ptr, d),
        cairo_move_to=(void, ptr, d, d),
        cairo_show_text=(void, ptr, s),
        cairo_surface_destroy=(void, ptr),
        cairo_destroy=(void, ptr))
    for name, (ret, *args) in signatures.items():
        fn = getattr(lib, name)
        fn.restype = ret
        fn.argtypes = args
    return lib


def validate_profile(meta, profile):
    if not isinstance(profile, int) or isinstance(profile, bool) or not 0 <= profile < len(meta['profiles']):
        raise ValueError("Invalid invoice profile")
    item = meta['profiles'][profile]
    if item['px'] not in (18, 20, 22, 24) or item['family'] not in meta['fonts']:
        raise ValueError("Unexpected font or size")
    return item


class Reference:
    PAD = 16
    WIDTH = 200
    HEIGHT = 40

    def __init__(self):
        self.meta = load(INPUT / "archive.json")
        self.lib = runtime()
        self.cairo = self.lib.cairo_version_string().decode()
        if self.cairo != self.meta['cairo']:
            raise RuntimeError("Reference Cairo version mismatch. Stop and review the baseline.")
        self.checked = set()
        self.calls = 0

    def verify(self, profile):
        p = validate_profile(self.meta, profile)
        family = p['family']
        if family not in self.checked:
            names, path = call("fc-match", "-f", "%{family}\n%{file}", family).decode().splitlines()
            if (family not in names.split(',') or
                    digest(Path(path).read_bytes()) != self.meta['fonts'][family]['sha256']):
                raise RuntimeError("Font substitution or mismatch for " + family)
            self.checked.add(family)
        return p

    def render(self, profile, amount):
        digits(amount)
        p = self.verify(profile)
        c, pad = self.lib, self.PAD
        w, h = self.WIDTH + 2 * pad, self.HEIGHT + 2 * pad
        surface = c.cairo_image_surface_create(0, w, h)  # ARGB32
        try:
            if c.cairo_surface_status(surface):
                raise RuntimeError("Could not allocate reference surface")
            ctx = c.cairo_create(surface)
            try:
                c.cairo_select_font_face(ctx, p['family'].encode(), 0, 0)
                c.cairo_set_font_size(ctx, p['px'])
                c.cairo_move_to(ctx, pad, 29 + pad)
                c.cairo_show_text(ctx, amount.encode("ascii"))
                self.calls += 1
                c.cairo_surface_flush(surface)
                if c.cairo_status(ctx) or c.cairo_surface_status(surface):
                    raise RuntimeError("Reference renderer error")
                stride = c.cairo_image_surface_get_stride(surface)
                pixels = ct.string_at(c.cairo_image_surface_get_data(surface), stride * h)
                raw = np.frombuffer(pixels, dtype=np.uint32).reshape(h, stride // 4)
                alpha = (raw[:, :w] >> 24).astype(np.uint8)
                plane = alpha[pad:pad + self.HEIGHT, pad:pad + self.WIDTH].copy()
                if not plane.any() or np.count_nonzero(alpha) != np.count_nonzero(plane):
                    raise RuntimeError("The full label lies outside the reference viewport")
                return plane
            finally:
                c.cairo_destroy(ctx)
        finally:
            c.cairo_surface_destroy(surface)


def measurements(plane):
    if plane.shape != (40, 200) or plane.dtype != np.uint8 or not plane.any():
        raise ValueError("Not one 200 by 40 opacity plane")
    return np.array([np.flatnonzero(plane.any(axis=0))[-1] + 1,
                     float(plane.sum()) / 255.])


def build(folder, variant):
    table = {'draft': 112, 'revision': 128, 'archive': 144}
    if variant not in table:
        raise ValueError("Unknown invoice version")
    fixture = ROOT / 'invoice.c'
    required = load(INPUT / 'archive.json')['source_sha256']
    if digest(fixture.read_bytes()) != required:
        raise RuntimeError("Bundled invoice source differs from the recorded fixture")
    exe = Path(folder) / variant
    call('cc', '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror',
         '-DBOX=' + str(table[variant]), str(fixture), '-o', str(exe), '-l:libcairo.so.2')
    return exe


def invoice_batch(exe, verified, amounts):
    if not amounts:
        raise ValueError("Empty invoice run")
    for text in amounts:
        digits(text)
    results = call(str(exe), verified['family'], str(verified['px']),
                   payload=('\n'.join(amounts) + '\n').encode("ascii"))
    return np.frombuffer(results, dtype=np.uint8).reshape(len(amounts), 40, 200)
