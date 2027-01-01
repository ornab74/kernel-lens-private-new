# Can a native model write useful Linux applications?

We are extending the [first binary lab](../INNOVATIONS.md) from a
single-byte function to programs that have to carry state across reads,
allocate work space, order records, interpret structured input or emit
a standard file format. This plan precedes implementation. Later
measurement schedules will fix datasets, baselines and sample counts
before timing.

## Scope

Use the Linux x86-64 ABI on a little-endian machine with 4 KiB pages.
The four stdin-to-stdout tools will implement fixed-string search and
count, signed 64-bit sorting, HTTP access log aggregation and Netpbm to
PNG encoding. A fifth target is Linux classic BPF for admitting local
telemetry records to a private Unix datagram socket. Each target has five
binary prompt choices. For applications one choice sets the I/O block
size. A search phrase is data and must stay on a non-executable page.

A frozen vocabulary and prompt order constrain the interface. I will
supply native training labels as literal instruction encodings with a
fixed layout. Train an additive multi-output regression directly on file
bytes using the 16 even-parity configurations of each target. Reserve
all 16 odd-parity combinations per target for evaluation. No output
coordinate of a held-out file enters the numerical fit. This is a test
of composition inside a designed family. It is possible for the author
to make the layout more learnable. The split cannot establish transfer
to unseen algorithms or free-form language.

The production path for this experiment must consist of a standalone
Linux executable reading a prompt and writing a file. No source
translation, external assembler, compiler, linker, Python, network
service or dynamic loader in this step. Train and audit separately.
Require exact file equality to the intended label on every discrete
configuration. Report how many held-out files a nearest training
example would reproduce. Refuse unsupported requests. Use a fixed
platform and require a new audit for different weights or vocabulary.

## Recovery and validation

Run generated files before building a C reference. Recover readable C
from recognized executable bytes and policy records using separate
decoding rules. Require verification of the complete file including
all unrecognized regions. The recovered source expresses behavior
and can use a different algorithm. It cannot reconstruct comments,
original names or arbitrary foreign binaries.

Use an independent specification and real process boundaries. Include
invalid inputs, non-ASCII bytes, absent final delimiters, chunk
boundaries, empty streams, integer extremes and decoded image pixels.
Test generated and recovered implementations. Compare against standard
utilities where semantics agree. Include realistic multi-megabyte data.
Keep the C compiler in the validation and comparison stage only.

## Kernel work

Install a narrow seccomp filter inside each standalone application,
after setting no-new-privileges and before processing input. Require
failure to install to stop the worker. Compare allowed and denied
operations in dedicated test processes. Keep the writer, policy and
worker in separate roles. Programs must run without privileged host
changes. Do not install a kernel or alter host-wide controls.

Use the same byte predictor for an in-kernel classic BPF data filter.
Compare kernel admission against reading all local records and
selecting the same records in userspace. Test with a private socket
pair, including the case where all messages should pass. Measure both
host time and guest kernel instructions. Check that every decision
matches an independent schema. Test inside isolated Linux QEMU guests
with no external communication. Keep the preexisting kernels and
the [previous release record](../../hyperscale/release.json) intact.
These experiments extend running Linux through supported interfaces.
They cannot establish a whole-kernel speedup or remediation of a CVE.

## Evidence rules

Publish the model, direct executables, selected inputs, recovered source,
verification code, failure cases and raw timing observations. Separate
generation, validation, execution and VM measurement. Report results
per application and per workload, including slowdowns. Preserve any
failed registered outcome. Identify development tests as such. New
evidence must have a separate directory from the previous studies.
