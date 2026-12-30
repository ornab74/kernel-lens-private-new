# NFC LLCP DM audit candidate

This branch studies one newly identified audit candidate. It is not an assigned CVE or a proven zero-day. No external disclosure, network traffic, hardware testing or deployment is included.

`nfc_llcp_recv_dm()` reads the reason byte at `skb->data[2]`. The direct receive entry checks only the two-byte LLCP header. The AGF path also admits an inner PDU of two bytes. Consequently, a truncated DM frame reaches a read outside its logical received payload. A valid nonlinear three-byte DM can likewise have only two bytes in its linear head. Actual skb allocation padding can make this uninitialized-tailroom consumption rather than an allocation-boundary overread.

The same DM function is present in Linux 6.12.123 and upstream commit `f69035c81d74357401522b7e4275fa6d7f482a85`, the observed master head on 2026-12-30. Source snapshots, commit metadata and hashes are retained. Bounded commit searches found an analogous documented I/RR/RNR length guard already present in this release; they do not establish novelty or absence of another report.

`nfc-dm-min-length.patch` makes the static DM parameter mutable and calls `pskb_may_pull(skb, LLCP_HEADER_SIZE + sizeof(reason))` before reading the header/reason. This rejects truncated frames and linearizes a present reason byte. It changes only `net/nfc/llcp_core.c`.

The fixture retains complete exact-source DM, receive dispatcher, direct entry, AGF parser, NFC receive allocator and header-helper functions. Surrounding skb storage, socket lookup, locks and references are modeled. Strict allocations expose logical payload/head overreads to ASAN; separate padded cases show that identical received payloads produce different lookup branches solely from bytes outside that payload. This semantic padding check does not rely on a physical allocation OOB claim.

Each original source variant has six strict sanitizer failures and four padding-dependent cases. Each patched variant passes all47 cases, preserving32 valid linear-frame controls and five existing malformed-frame rejection controls. Four nonlinear controls are included among the previously failing cases. Across before/fixed release and upstream variants,188 fixture subprocesses are retained. The first compile-only scaffold failure is preserved in `preflight-01`; it produced no oracle labels.

Run the fixture once in a fresh output directory with `python3 -B verify.py`. `PROTOCOL.json` records the exact sources, cases, compiler and sanitizer settings before execution. `RESULTS.json` binds the patch and original-source guard. No fixture result proves real kernel slab OOB, hardware reachability, races, exploitation or privilege impact.

`build_object.py` optionally compiles only `net/nfc/llcp_core.o` before/after in an isolated official6.12.123 source tree and a separate NFC-enabled configuration, at one job. LLCP objects are part of the CONFIG_NFC aggregate; there is no separate LLCP configuration switch. It creates neither a bootable kernel nor a performance result. Accepted throughput source, configuration, caches and models remain unchanged. Temporary source/build files live in a private shared-memory directory and are removed after successful retained-object proof.
