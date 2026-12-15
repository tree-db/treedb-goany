# Native qualification

Run `bash scripts/qualify.sh` from this repository. Use Linux with Git, tar,
Python 3.10+, Go 1.26.3, Make, a C++20 toolchain (g++), stable rustc and Node
22. This builds Goany with CGO for AStyle. The Go references run with CGO
disabled. Missing tools, generation or compilation errors, output drift and
differential mismatches fail the command.

The run uses the [TreeDB commit](manifests/revisions.txt) shared with the census
and the [native compiler commit](manifests/native.txt) from tree-db/goany.
The static census keeps its original compiler baseline for comparison.

CI also checks the [measured compiler](manifests/measured.txt) when it differs.
Use `bash scripts/qualify.sh --measured` to reproduce the published rows.
The [changes since measurement](https://github.com/tree-db/goany/compare/ed2e11b4ab02ed959e285ddd56b27a30c3051624...cb402924b2a0834979b459d0bc75a7ab801b2d34)
include integral constant shift counts in libraries and fixes to unsigned
masks, shift expressions and Rust closures in program mode. Smoke checks
verify outputs only.

The script fetches those commits from GitHub into temporary repositories, verifies
their identities and stages Git archives. To use local mirrors, set
`GOANY_SRC` and `TREEDB_SRC` to absolute paths of Git repositories containing
those commits. No inputs are read from the mirrors' working files.

## What can be reused today?

| Input | Verified path | Evidence |
|---|---|---|
| `ValueLogFileID`, `IsValueLogFileID`, `ValueLogSegmentID` | C++17 header and Rust crate | File markers, including both sides of the high bit |
| `ValuePtrMarkGrouped`, `ValuePtrRecordLength`, `ValuePtrSubIndex` | Same libraries, including transitive helpers | All 256 sub-indices, four lengths and a separate mixed-word timing loop |
| `appendEscaped` | C++20 and JS programs | Output length and every byte for 256 keys |
| `DotFloat32Scalar` | C++17, Rust and JS programs | Equal and unequal lengths, plus JS cancellation |

Only the first two rows are library exports. The [compiler contract](https://github.com/tree-db/goany/blob/cb402924b2a0834979b459d0bc75a7ab801b2d34/LIBRARY.md)
covers unsigned scalars, booleans, flat records and direct calls. A manifest
can replace a reachable scalar helper with a separately supplied native
implementation. That boundary requires its own correctness tests. The program
controls still need slice, loop and ownership support before they can become
library exports. No C backend or shared ABI is qualified.

The [census](reports/scorecard.json) found 7,299 of 36,041 declarations
without a modeled call-graph blocker. It cannot predict how many will compile.
External calls alone account for 11,539 excluded declarations with no other
modeled blocker. Prioritize a specific caller and its reachable helpers before
adding bindings. Test observable behavior and verify the cost of crossing the
boundary on that caller.

## How to choose the next function

Start with a TreeDB caller and identify what prevents its reachable Go code
from compiling. Prefer a small boundary used in real reads or writes that
also exercises a reusable compiler feature. Check output equivalence, allocation
behavior and paired timings before taking on another feature. A large count of
eligible functions alone says little about the value of a port.

1. Keep the six page exports as the library gate. For example, the
   [grouped value reader](https://github.com/tree-db/treedb/blob/b2d155005926a0b7b86ed82b3ad0f44ee91e1318/internal/valuelog/read_grouped_batch.go#L23-L27)
   compares record lengths across pointers. The current test covers the
   metadata operations, excluding I/O and the complete read.
2. For a slice and ownership milestone, start with
   [MVCC key Append](https://github.com/tree-db/treedb/blob/b2d155005926a0b7b86ed82b3ad0f44ee91e1318/internal/mvcckey/codec.go#L63-L75). It calls the
   escaping helper with a prepared destination. Measure spare capacity,
   forced growth and input aliasing against Go before drawing conclusions
   from the current short-key control.
3. Keep scalar dot as a Goany control for read-only slices and float32
   semantics. The [dense column wrapper](https://github.com/tree-db/treedb/blob/b2d155005926a0b7b86ed82b3ad0f44ee91e1318/internal/typedcolumn/dense_dot.go#L10-L17)
   exposes both dispatched and scalar entry points. Normal
   [amd64](https://github.com/tree-db/treedb/blob/b2d155005926a0b7b86ed82b3ad0f44ee91e1318/internal/vectorops/dot_amd64.go) and
   [arm64](https://github.com/tree-db/treedb/blob/b2d155005926a0b7b86ed82b3ad0f44ee91e1318/internal/vectorops/dot_arm64.go) builds dispatch to SIMD
   libraries. Short amd64 inputs can take a local
   [assembly path](https://github.com/tree-db/treedb/blob/b2d155005926a0b7b86ed82b3ad0f44ee91e1318/internal/vectorops/dot_amd64.s).
   The [portable fallback](https://github.com/tree-db/treedb/blob/b2d155005926a0b7b86ed82b3ad0f44ee91e1318/internal/vectorops/dot_fallback.go)
   calls the scalar implementation. To assess a production vector caller,
   compare the actual dispatched implementation and account for native
   bindings, CPU features, dimensions and floating-point differences.

## What passes mean

The native library test copies engine/page/value_log.go and value_ptr_flags.go
verbatim alongside the exact ValuePtr declaration from page.go. It exports six
functions into a C++17 header and a Rust library. Each backend must reproduce
its source bytes twice. Independent clients process the same input stream as
a Go program importing the full original treedb.dev/engine/page package.

- 256 file IDs include zero, the marker boundary and all bits set. Compare the
  marked value, both marker tests and the stripped segment ID.
- 1,024 grouped pointer cases cross every sub-index with 0, 1, 65,535 and
  8,388,607. Compare the encoded word, recovered length and recovered index.

Ordinary program controls separately extract appendEscaped from the original
MVCC codec and copy the scalar dot product from internal/vectorops. Each
control is compared with Go compiled from the same fixture. They cover the
256 possible interior key bytes on C++ and JavaScript, all 129 equal lengths
from 0 through 128 plus 128 unequal length pairs on C++17, Rust and JavaScript, and a float32
cancellation in JavaScript. Each dot case prints both input lengths followed by its result. The dot control uses integer-valued
inputs and disables C++ multiply-add contraction. These cases do not establish
general numerical or storage compatibility.

Each rate is one invocation including process startup, formatting and pipes.
This is a smoke measurement. Separate allocation probes cover Go and C++ in benchmark mode. Reported rates cannot establish a speedup.

See the [recorded Linux results](reports/native.md) for inputs and output digests.

For paired in-process timings, compiler costs and allocation probes,
see [the performance protocol](PERFORMANCE.md). The short CI check verifies
that every benchmark client runs and agrees with Go.
