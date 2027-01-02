# Programs from free-form requests

The [earlier experiment](../apps/README.md) uses a fixed order of
phrases and predefined application runtimes. This study asks a harder
question. Can an offline model invent a whole application, including its
control flow, from ordinary prose? Can a second model write the actual
machine instructions, and can a reader recover useful C after the
request and model response are gone?

## Boundaries established before development

* Accept free text. Use one local instruction model, a vocabulary of
  low-level actions, an ABI and explicit resource limits. Do not give
  the model example applications, a program catalogue, held-out answers,
  a source retrieval service, a remotely executing agent or shell access.
  The writer must have no task-specific generator or application template.
* Generate the operations, data references, loops and branches for each
  new request. Use a separate learned projection for the variable-length
  native instruction bytes. Build the Linux x86-64 ELF container directly.
  There is no external compiler, assembler or linker on the application
  generation path. Report the trained representation, all deterministic
  layout work and all prebuilt components. Instruction selection and
  layout are still forms of code generation.
* Allow a shared, audited support library for primitive operations such as
  input, output, bounded arrays, strings, arithmetic and resource limits.
  A compiler can build this library during development, a conventional
  assembler can label individual training examples, and compilers can
  evaluate C recovered after prediction. Account for those roles. No
  application-specific logic can be hidden in the library.
* Restrict the applications to finite stdin-to-stdout computation in an
  ordinary unprivileged Linux process. No shell, system administration,
  external file access, networking or raw machine-code interface. Refuse
  unsupported requests. Accepting arbitrary text does not imply that every
  request is understood. Consider generation a proposal pending checks.
* Require a structural reader independent of the writer. Verify the
  complete image, valid machine operations, control-flow destinations,
  memory references, invariant library and resource checks. Recover
  equivalent source from the ELF without embedded source or prompts.
  Do not claim recovery of original identifiers, formatting or comments.

## Evidence

1. Separate development and evaluation. Publish training identities,
   backend, instruction checks and prompts for the language model. Use
   a predeclared evaluation panel after pilot work. Freeze fixtures and
   independent expected behavior before collecting scored responses.
2. Include free-form requests that need different algorithms, including
   branching, nested traversal, indexed memory, strings and aggregate
   reports on repository data. Include paraphrases and out-of-scope or
   underspecified tasks. Do not count paraphrases as new algorithms.
3. Preserve first attempts including refusals, syntax errors and wrong
   answers. Report any model retries and engineer-written corrections
   separately. Use only designated development checks for feedback.
   Keep additional tests hidden from the generation call. If we change
   the generator after seeing a test, label that result retrospective.
4. Generate and verify the ELF before recovery. Require independent
   reference behavior on all assigned inputs, including exit codes and
   exact bytes. Compare the direct implementation, a separately written
   evaluator and compiled C. An exact round trip can still implement
   the wrong request. Record both kinds of error.
5. Time language inference, numerical emission, reading, C recovery,
   compilation and process execution separately. Include real end-to-end
   request costs. Use paired, balanced repetitions and check all outputs.
   Preserve losses, hardware details and raw observations. A fast emitter
   cannot establish that language inference is faster than compiling C.
6. Commit the tools, model for the byte predictor, documentation,
   checked examples and evidence. Supply immutable references for large
   third-party weights. Verify replay from a clean checkout without a
   model download and document how to run fresh requests with the model.
