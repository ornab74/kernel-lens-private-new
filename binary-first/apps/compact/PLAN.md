# Reducing kernel work while keeping every admission rule

The first filter prevents delivery of records outside a selected telemetry
schema. It also adds about 28% to the kernel instruction count with only
valid messages and single I/O. Dropping validation to win a timing test
would change the contract. This follow-up keeps all predicates.

The alternative will use two four-byte network-order loads. Test a single
interval for tag, version and severity. The device and event ranges are
both powers of two. Subtract their two lower endpoints as one 32-bit
integer, then require every bit outside the two allowed subfields to be
zero. Keep the exact frame length test, unchanged return values, and the
lock on the receiver. Train a new byte matrix from the even-parity half
of this family and use the existing native inference path.

Before measuring performance, decode the actual predicted instructions,
check all branch targets and establish the exact accepted header set for
all 32 configurations. In particular, account for subtraction underflow
and carries. Repeat the Linux packet and recovered C checks, including
malformed records. A new timing schedule will freeze the alternatives,
orders, counts and fixtures, adding telemetry derived from all 16,384
requests in the local Nginx log. The original measurement remains
unchanged even if its conclusions do not reproduce.
