# From prompts to executing programs inside Linux

[Registered test](PLAN.md) · [Boot inventory](schedule.json) · [Serial logs and counters](observations) · [Checked results](results.json) · [Run instructions](../REPRODUCE.md#rerun-the-guest-experiments)

The experiment asks whether the entire prediction and execution step
can take place in a minimal Linux installation without a compiler.
All six releases passed. Each boot starts with exactly three executable
files in its initial filesystem.

| File | What it contains |
|---|---|
| `init` | A static supervisor built on the host with GCC and libcrypto |
| `writer` | The fitted predictor for search, sorting, HTTP, image conversion and the local socket filter |
| `tables` | The [third table predictor](../table/README.md) |

Training, the design of the runtimes and the construction of the
supervisor all happened earlier. The [image builder](guest.py) puts
the prompt files, input data and expected decisions into the image.
It checks the list of files and looks for every complete expected
output program in the uncompressed archive. All eight are absent.
There is no shell, Python, C, compiler, linker, external disk or
network device. The writers do include reusable program bytes and
fitted coefficient tables. Generation specializes this existing
knowledge to the request.

## What happens at boot

1. The [supervisor](check.c) prepares an empty work directory.
   A child drops supplementary groups, adopts UID and GID 65534 and
   sets `no_new_privs`. A deliberately unsupported prompt must return
   exit status 2 and an empty file.
2. A fresh numerical writer process reads each request. A successful
   invocation produces a data file. The supervisor checks its length
   and SHA-256 against the registered reference. It grants execute
   permission only to a matching CPU program. The socket filter
   remains a non-executable file.
3. The supervisor runs seven programs on real saved inputs. Search
   uses Linux logs, sorting uses symbol data, and image conversion
   uses a screenshot. Three table jobs annotate, summarize and
   histogram the 395,561-entry Linux symbol index. The remaining job is
   the HTTP report described below. Every result must match its
   published length and digest. A child also tests a copy of the
   15-instruction seccomp policy extracted from a generated file.
4. The supervisor checks completion. The guest shuts down and all
   generated programs, files and sockets disappear. The host saves
   the serial transcript, counter output, kernel identity, tool
   identities and initial file inventory.

### From the socket to a finished report

The guest creates a private Unix datagram pair, attaches the generated
80-byte filter to the receiver and locks it. Each 256-byte message
carries a structured header and a local server log record. The test
checks acceptance and the order and content of the delivered records.
A [separate validation of the contract](../RESULTS.md#linux-admission)
covers the header predicate. This demonstration uses a trusted
mapping of HTTP responses to that header.

Of 16,384 records per boot, exactly 5,734 reach the generated HTTP
reporter. Its output columns are status, count, total bytes, minimum
bytes and maximum bytes.

```text
403,1639,18029,11,11
404,2457,29484,12,12
503,1638,19656,12,12
```

## Six independent boots with the same requests

| Check | Per boot | Across six releases |
|---|---:|---:|
| Correct generated files | 8 | 48 |
| Correct application outputs | 7 | 42 |
| Rejected prompt with no output | 1 | 6 |
| Matched socket decisions | 16,384 | 98,304 |
| Delivered records | 5,734 | 34,404 |
| Permitted / denied seccomp checks | 2 / 6 | 12 / 36 |
| Instruction intervals including controls | 19 | 114 |
| Empty controls | 2 | 12 |

These are repeated instances of eight requests. We booted Linux
6.12.100, 6.12.122, 6.12.123, 6.12.124, 6.13.12 and 6.14.11 in
one-vCPU QEMU. Each release contributed one functional boot. The
[replay](run.py) rejects an unexpected transcript, missing control,
incorrectly identified image, pilot record or host-reported failure.

One observation motivated a [separate batch study](../bulk/README.md).
For each release we summed high-address instructions over its eight
successful creation intervals and divided by all instructions in those
intervals. The median share was **98.38%**. This proxy includes fork,
descriptor setup, exec, kernel I/O, waiting and teardown. It excludes
opening the initial files and hashing the result. It cannot tell us
which syscall dominates, or how much elapsed time can be saved. The
next study holds the 256 outputs constant while changing invocation
count.
