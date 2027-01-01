# Can the neural program itself dispense with a language runtime?

The Python tests produce ordinary Linux executables. They still require a
Python environment for inference. The next experiment moves the entire
inference and generation path into one fixed x86-64 ELF.

## Contract

`proof-brain` receives exactly 256 output levels on standard input followed
by EOF. A successful request writes one complete x86-64 scalar ELF to
standard output. A rejected prediction writes zero bytes and exits with
status 2. Incorrect input length or an I/O error returns status 1. As with
other Linux programs a signal can end a process, and an interrupted output
stream can contain a partial file. A caller should keep output only after
checking the exit status and validating its length.

The proposed generator includes the frozen relation encoder, conditional
bit model, normalized feature tables, canonical ELF prefix, and 30 arithmetic
reference functions. All are read-only. It uses a separate work area for
the intermediate state, activations and proposed output. It never executes
the proposed program. The only required operating-system operations are
reading the request, writing an accepted result and exiting.

1. For each word, construct the observed relation, check it is a function
   and fill its gaps under the [predeclared rule](BITS.md).
2. Evaluate the frozen matrices with SSE2 pairs of doubles and single
   precision stored coefficients. Generate the 64 successive bits in
   [causal order](CAUSAL.md).
3. Compare the predicted word against the fixed legal words. Reject
   unknown patterns. Copy the predicted bytes unchanged for a recognized
   word. Advance the 256 intermediate values via its exact reference table.
4. At STOP or after four words, compare **all** final values with the
   request. Only an exact match may reach the output syscall.

The writer in this repository lays out literal instruction bytes, constants,
weights and offsets. A prebuilt copy of `proof-brain` should need no
interpreter, library, assembler, linker or compiler, including while it
generates the next program. The system and the training environment
have their own prior build costs.

## Validation

Keep the causal model's accuracy test separate. This is an implementation
agreement test against that model. Run the native generator on every
reserved four-step response. Compare acceptance and every accepted byte
with the Python model. Re-read all accepted executables against the
expected curve before exercising them in separate Linux processes.
Include short, long and empty inputs, the identity and a nonmonotone
response. Retain every discrepancy, including floating-point disagreements.
Measure the creation time separately on a pinned CPU with the kernel
guests idle. Failures count toward the cost of trying predictions.
