#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Native byte checks of the exact reporting helpers with the release's MIB names."""
from pathlib import Path
from runpy import run_path
import json
import argparse
import re
import tempfile
import subprocess
import hashlib

decimal=run_path(str(Path(__file__).with_name("decimal_cases.py")))
body=decimal["body"]
ROOT=decimal["ROOT"]

RUN=r"""
#define CHECK(test, format, value) do {                                     \
    memset(raw,'@',sizeof(raw));                                            \
    struct seq_file buf={raw,cap,start};                                    \
    test;                                                                   \
    int width=snprintf(reference,sizeof(reference),format,value);           \
    assert(width>0 && (size_t)width<sizeof(reference));                     \
    size_t desired=start+width;                                             \
    if(desired>=cap){assert(buf.count==cap);overflows++;}                   \
    else{                                                                   \
      assert(desired==buf.count);                                           \
      assert(!memcmp(raw+start,reference,width));                           \
      completed++;                                                          \
    }                                                                       \
    for(size_t i=0;i<start;i++) assert(raw[i]=='@');                        \
    for(size_t i=cap;i<sizeof(raw);i++) assert(raw[i]=='@');                \
  } while(0)
int main(void) {
    unsigned long long completed=0,overflows=0;
    unsigned long long values[]={0,1,2,3,4,5,6,7,8,9,10,11,99,100,999,1000,
          65535,65536,99999999,100000000,UINT_MAX,UINT_MAX+1ULL,LLONG_MAX,ULLONG_MAX};
    char raw[128],reference[128];
    for(size_t cap=0;cap<=96;cap++){
        for(size_t start=0;start<=cap;start++){
            for(size_t n=0;n<sizeof(names)/sizeof(names[0]);n++){
                CHECK(snmp_seq_put_name(&buf,names[n])," %s",names[n]);
            }
            for(size_t n=0;n<sizeof(values)/sizeof(values[0]);n++){
                CHECK(seq_put_decimal_ull(&buf," ",values[n])," %llu",values[n]);
            }
        }
    }
    printf("%llu %llu\n",completed,overflows);
}
"""


def check(src,key):
    vs=(src/"lib/vsprintf.c").read_text()
    patch=ROOT/"builds"/key/"source"
    fs=patch/"fs/seq_file.c"
    seq=(fs if fs.exists() else src/"fs/seq_file.c").read_text()
    original=(src/"net/ipv4/proc.c").read_text()
    after=(patch/"net/ipv4/proc.c").read_text()
    assert after.count("snmp_seq_put_name(seq,")>=5
    assert after.count('seq_put_decimal_ull(seq, " ",')>=5
    signed='seq_printf(seq, " %ld", buff[i]);'
    assert original.count(signed)==after.count(signed)==1
    names=sorted(set(re.findall(r'SNMP_MIB_ITEM\("([A-Za-z0-9_]+)"',original)))
    assert len(names)>100
    code=decimal["HEADER"]+vs[vs.index("static const u16 decpair"):vs.index(
            "#elif BITS_PER_LONG == 32",vs.index("static const u16 decpair"))]+"#endif\n"
    code+=body(vs,"int num_to_str(")
    for entry in ("static void seq_set_overflow(","int seq_write(","void seq_putc(","void __seq_puts("):
        code+=body(seq,entry)
    code+="#define seq_puts __seq_puts\n"
    for entry in ("void seq_put_decimal_ull_width(","void seq_put_decimal_ull("):
        code+=body(seq,entry)
    code+=body(after,"static void snmp_seq_put_name(")
    code+="static const char *names[]={"+",".join(map(json.dumps,names))+"};\n"
    code+=RUN
    with tempfile.TemporaryDirectory() as t:
        c=Path(t)/"comparison.c"
        binary=c.with_suffix("")
        c.write_text(code)
        subprocess.run(["gcc","-O2","-Wall","-Werror","-fno-strict-aliasing",
                        "-o",binary,c],check=True)
        complete,overflows=map(int,subprocess.check_output([binary]).split())
    return dict(build=key,distinct_names=len(names),complete=complete,overflow=overflows,
                tests=complete+overflows,harness=hashlib.sha256(code.encode()).hexdigest())


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("source",type=Path)
    args=p.parse_args()
    print(json.dumps([check(args.source,key) for key in ["mib","stack"]],indent=2))
