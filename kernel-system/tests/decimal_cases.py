#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run upstream and proposed C bodies with the same inputs on amd64 Linux."""
import argparse
import hashlib
import json
import platform
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HEADER = """// SPDX-License-Identifier: GPL-2.0-only
#include <stdio.h>
#include <string.h>
#include <assert.h>
#include <stdint.h>
#include <limits.h>
typedef uint16_t u16;
typedef uint64_t u64;
#define __force
#define __aligned(n) __attribute__((aligned(n)))
#define noinline_for_stack __attribute__((noinline))
#define BITS_PER_LONG 64
#define BITS_PER_LONG_LONG 64
#define cpu_to_le16(x) (x)
#define do_div(n,d) ({ unsigned __r = (n) % (d); (n) /= (d); __r; })
struct seq_file { char *buf; size_t size; size_t count; };
"""
MAIN = r"""
int main(void) {
    const unsigned long long values[] = {0,1,2,3,4,5,6,7,8,9,10,11,99,100,9999,10000,
        99999999,100000000,9999999999999999ULL,10000000000000000ULL,ULLONG_MAX};
    const char *delims[] = {NULL, "", " ", "\t", ": ", "Rss:           ", " kB\nPrivate_Hugetlb: "};
    const unsigned widths[] = {0,1,2,3,4,5,6,7,8,9,10,16,19,20,21,32,64,UINT_MAX};
    char a[96], b[96], want[128];
    uint64_t count=0, complete=0, full=0;
    for (size_t n=0; n<sizeof(values)/sizeof(values[0]); n++)
    for (size_t w=0; w<sizeof(widths)/sizeof(widths[0]); w++)
    for (size_t d=0; d<sizeof(delims)/sizeof(delims[0]); d++)
    for (size_t size=0; size<=64; size++)
    for (size_t start=0; start<=size; start++) {
        struct seq_file x = {a, size, start}, y = {b, size, start};
        memset(a, 'X', sizeof(a));
        memset(b, 'X', sizeof(b));
        before(&x, delims[d], values[n], widths[w]);
        after(&y, delims[d], values[n], widths[w]);
        assert(x.count == y.count && !memcmp(a,b,sizeof(a)));
        if (x.count < x.size) {
            assert(widths[w] != UINT_MAX);
            int len = snprintf(want, sizeof(want), "%s%*llu",
                        delims[d] ? delims[d] : "", (int)widths[w], values[n]);
            assert(len >= 0 && (size_t)len == x.count-start);
            assert(!memcmp(a + start, want, len));
            complete++;
        } else {
            full++;
        }
        count++;
    }
    printf("%llu %llu %llu\n", (unsigned long long)count, (unsigned long long)complete,
           (unsigned long long)full);
    return 0;
}
"""


def body(s, prefix):
    a = s.index("\n" + prefix) + 1
    b = s.index("\n}", a) + 2
    return s[a:b] + "\n"


def check(src, candidate):
    if platform.machine() != "x86_64":
        raise ValueError("amd64 harness")
    fs = (src / "fs/seq_file.c").read_text()
    vs = (src / "lib/vsprintf.c").read_text()
    after = candidate.read_text()
    prefix = "void seq_put_decimal_ull_width("
    assert body(fs, prefix) != body(after, prefix)
    assert fs.replace(body(fs, prefix), body(after, prefix)) == after
    c = HEADER + vs[vs.index("static const u16 decpair"):vs.index("#elif BITS_PER_LONG == 32",
                  vs.index("static const u16 decpair"))] + "#endif\n"
    c += body(vs, "int num_to_str(")
    for start in ["static void seq_set_overflow(", "int seq_write(", "void seq_putc(",
                  "void __seq_puts("]:
        c += body(fs, start)
    c += "#define seq_puts __seq_puts\n"
    for version, name in ((fs, "before"), (after, "after")):
        c += body(version, prefix).replace("seq_put_decimal_ull_width", name, 1)
    c += MAIN
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / "test.c"
        binary = Path(tmp) / "check"
        source.write_text(c)
        subprocess.run(["gcc", "-O2", "-Wall", "-Werror", "-fno-strict-aliasing", "-o",
                        binary, source], check=True)
        n, ok, full = map(int, subprocess.check_output([binary]).split())
    return dict(cases=n, complete=ok, overflow=full,
                generated_c=hashlib.sha256(c.encode()).hexdigest(),
                upstream=hashlib.sha256(fs.encode()).hexdigest(),
                candidate=hashlib.sha256(after.encode()).hexdigest())


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("src", type=Path)
    ap.add_argument("--candidate", type=Path, default=ROOT / "builds/digits/source/fs/seq_file.c")
    print(json.dumps(check(**vars(ap.parse_args())), indent=2))
