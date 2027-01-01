# First successful raw bit prediction

This is zero-based case 13 in [the held-out run](../results/bit-score.json).
It is the first successful raw prediction in evaluation order. Thirteen
earlier cases failed. This example shows what worked once. The raw
model succeeded on 372 out of 15,210 cases overall.

Input [response.u8](response.u8) lists the desired byte value at each
gray level. The network predicted four words. Removing only right-hand
padding produced this 20-byte arithmetic body.

```text
00 c0 19 d2 08 d0
00 c0 19 d2 08 d0
04 08 19 d2 08 d0
d0 e8
```

The [535-byte executable](predicted) contains those exact bytes at offset
514, a single return byte at the end, and a fixed ELF header and host
loop before the predicted region. The loop reads one stream and writes
the transformed stream. The [C function](pixel.c) came from the output
file. Run these commands in `lab` on x86-64 Linux with NumPy installed.

```sh
python3 -B bitwriter.py example/response.u8 --output from-bits
cmp from-bits example/predicted
python3 -B proof.py --inspect from-bits --source decoded.c
cmp decoded.c example/pixel.c
python3 -c 'import sys; sys.stdout.buffer.write(bytes(range(256)))' | ./from-bits > actual.u8
cmp actual.u8 example/response.u8
```

Both doublings and the addition saturate at 255. The last operation
divides by two, discarding the fractional part. The simplified function
is `min(127, 2*x + 4)`. The command never translates that expression.
