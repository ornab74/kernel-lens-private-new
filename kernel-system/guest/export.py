#!/usr/bin/python3.13
# SPDX-License-Identifier: GPL-2.0-only
"""An untouched Prometheus Node Exporter 1.9.0 with a local scrape client."""
import http.client
import re
import sys
import time
import urllib.parse
import json

name = sys.argv[1]
modes = {
    "netprobe": (40, ["netstat"]),
    "hostprobe": (20, ["netstat", "netdev", "meminfo", "vmstat", "stat"]),
    "fullprobe": (8, []),
}
if not __debug__:
    raise RuntimeError("checks disabled")
if name == "ready":
    for i in range(80):
        cx = http.client.HTTPConnection("127.0.0.1",9100,timeout=30)
        try:
            cx.request("GET", "/metrics?collect%5B%5D=netstat")
            result=cx.getresponse()
            body=result.read()
            assert result.status==200 and b"node_netstat_" in body
            cx.close()
            break
        except OSError:
            cx.close()
            time.sleep(.05)
    else:
        raise RuntimeError("exporter did not start")
    sys.exit(0)

repeats, only = modes[name]
client = http.client.HTTPConnection("127.0.0.1",9100,timeout=60)
params = urllib.parse.urlencode({"collect[]": only},doseq=True)
path = "/metrics" + ("?"+params if params else "")
total=0
for _ in range(repeats):
    client.request("GET", path,headers={"Accept-Encoding":"identity"})
    response=client.getresponse()
    raw=response.read()
    assert response.status==200 and raw.endswith(b"\n"), (response.status,raw[:220])
    assert b"node_netstat_Tcp_" in raw
    names = re.findall(rb'^node_scrape_collector_success\{collector="([^"]+)"\} (\S+)$',
                       raw, flags=re.M)
    successful={k.decode() for k,value in names if float(value)==1}
    needed=only or modes["hostprobe"][1]
    assert set(needed)<=successful, (name,successful,raw[:160])
    if only:
        assert set(only)==successful
    else:
        assert len(successful)>8
    if name!="netprobe":
        assert b"node_memory_MemTotal_bytes " in raw
        assert b"node_vmstat_pgfault " in raw
        assert b"node_network_receive_bytes_total{" in raw
    total+=len(raw)
client.close()
print("SCRAPES",name,repeats,total,len(successful),flush=True)
print("CHECK", name, repeats, flush=True)
