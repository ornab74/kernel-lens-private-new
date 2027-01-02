# Does the learned writer travel?

After free-form inference and parsing on the host, a user should be able
to carry the answer to a Linux machine without Python, a compiler or
model-serving software. This follow-up ports the **same fitted byte
function** to an independent C implementation. Export one fixed inference
program for all applications. Encode a model answer as bounded typed
actions with literal data and symbolic branch targets. No serialized
application text, opcodes, raw register addresses or machine-code edits
are accepted. This file is intermediate data, not a completed program.

* Require byte identity with the checked Python writer and independent
  decoding for each successful application from both experiments. Test
  round trips for larger synthetic compositions and reject malformed
  data. Confirm that a writer built before the scored answers were
  collected to completion handles those new answers unchanged.
* Check the actual Linux programs inside isolated QEMU guests. Use the
  six project reference releases 6.12.100, 6.12.122, 6.12.123, 6.12.124,
  6.13.12 and 6.14.11, subject to verifying their pinned images. Include
  the static writer and a supervisor, typed action data, checksums and
  test fixtures. No completed generated applications in the initial
  filesystem. No network, shell, attached filesystem or host sharing.
  Run the writer and generated application as an unprivileged user.
  Require matching the previously checked image hash before execution
  and exact output and status for two representative cases on every
  release. Include one larger workload per application on 6.12.123.
  Preserve inventories and results and disclose any deviations.
* This check measures portability. Do not interpret emulation time as
  performance. The [host timings](../study/TIMING.md) cover the Python
  engine. Measure the independent writer on the same host separately,
  including process startup and file output. It consumes an already
  parsed plan. There is no second claim about full language-inference
  latency or an absence of development-time compilers.

The CPU writer only produces bytes. It never runs generated applications.
An unrecognized file must not be executed. The shared ELF reader and
the trusted, previously measured digests remain the authority.
