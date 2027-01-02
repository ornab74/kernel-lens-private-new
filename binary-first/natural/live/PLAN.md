# Stateful Linux applications from unseen requests

## Scope

Build a second target for the language and byte models. A process can
receive a line, compute a reply, and wait for another line with its memory
intact. A verifier must read the expected response before sending the
next request. This rules out an implementation which collects all input
until EOF. The programs are unprivileged, single-process, in-memory
tools for a terminal or pipe. Their seccomp policy permits standard
streams and exit. No named files, networking, terminal control or
persistence across restarts.

Retain the numeric byte model. Only the primitive addresses, I/O
behavior, and the startup call displacement if needed can change. Build
the shared library once and publish the compiler and linker identities.
Check the fresh ABI, encoded image, and recovered sources. Do not
compile source to create a new application at request time. Restrict
input to `line()`. The first read of a new line flushes pending output.
Preserve LF, CRLF and a final unterminated input line according to the
batch line semantics. Enforce the same cumulative byte, action and work
limits. These experiments do not assume that an arbitrary program can
be expressed in this vocabulary.

## Design

1. Commit the generator, model manual and selection policy before
   committing the challenge requests. The manual can describe
   operations and general programming rules. It must contain no
   application skeletons or solved tasks. Do not pass application
   identifiers to the model. Use the same local model artifact and
   private socket as the main panel. Save every final answer.
2. Write eight new application requests with different state transitions.
   Include ordinary interactive sessions, empty sessions, fragmented
   reads, multiple commands in a write, deterministic randomized
   transcripts, and a larger replay for timing. Commit references and
   digests before sampling. Expose only two short transcripts per
   request to the selector. Do not request a second answer when
   examples already match. Publish raw local responses, repairs
   and any coding-assistant answers as separate evidence.
3. Stop selection before inspecting withheld results. For each selected
   proposal check exact status and every output byte on Linux. Check
   incrementality on designated sessions, including an input that
   remains open after the most recent command. Independently evaluate
   the normalized action stream on the short sessions. A protocol
   failure, timeout or resource error counts as failure.
4. Recover both C forms from each fully successful direct executable.
   Compile both with GCC and TinyCC, check all four builds. Publish
   trials for unsuccessful cases too. A failure of the local model
   must remain a failure in the local rate even if the assistant can
   supply a working program.
5. For successful applications record language generation, parsing,
   byte prediction, writing, recovery, C build and whole-process runtime.
   Measure response latency in a single long-running process. Verify
   outputs during timing. Preserve paired raw data, conditions and
   uncertainty. These measurements include Linux pipe overhead and
   scheduler noise.

As in the primary study, this panel is developer-designed. It can
demonstrate transfer to new tasks and interactive behavior. It cannot
establish the success rate of arbitrary natural-language programming.
