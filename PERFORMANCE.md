# Performance review

[Latest measurements](reports/performance.md) include the current decision,
allocation analysis and remaining performance gaps. The published run uses
[measured.txt](manifests/measured.txt). Pass `--measured` to reproduce that
revision. The default evaluates [native.txt](manifests/native.txt). CI runs
smoke checks on both when they differ. The current pin has no implied timing
result. When publishing a full run, update the measured pin, both reports
and the raw measurements together.
Run `python3 scripts/check_report.py` to verify pins, trial coverage and
the timing summaries in the JSON. CI checks these separately so that a stale
report never prevents collecting new samples.

Run `bash scripts/qualify.sh --bench smoke` to compile the performance
clients and check their outputs. CI runs this short form. For a decision, use
a quiet Linux amd64 host, pin to an available logical CPU and run

```bash
(
  set -euo pipefail
  out=$(mktemp -d)
  echo "Writing to $out"
  GOMAXPROCS=1 taskset -c 4 bash scripts/qualify.sh --bench full | tee "$out/qualification.log"
  sed -n 's/^BENCH //p' "$out/qualification.log" | python3 -m json.tool > "$out/samples.tmp"
  mv "$out/samples.tmp" "$out/measurements.json"
)
```

Choose a CPU in the host's allowed set. The JSON records the actual affinity,
toolchains, revision pins, generation and runtime samples, binary sizes and
census measurements. Host load, clock speed, cache state and scheduling can
affect the results. Repeat the run when making a performance decision.
Never gate CI on a timing from a shared runner.

## Reading the data

Each workload has one discarded pass and nine measured trials in the full
run. The order rotates each trial. Each client receives the same seed and
row count in a trial. A positive elapsed time, matching checksum and a
different checksum for every seed are mandatory. Differential tests run first
because a checksum alone can miss errors. Summary arrays contain minimum,
median and maximum ns/row and the median of paired time ratios to Go. Lower
is better. Keep the trial order when comparing changes. For each library
workload, investigate a repeatable ratio above 1.05 before adding features.

### Generated libraries

Each trial computes 16,777,216 rows in one process per client. Input synthesis
and checksum reduction are timed. Parsing, formatting, compilation and process
startup are excluded. Successive words use a wrapping 32-bit multiply and add.
The file ID case tags, tests and recovers an ID. The pointer case encodes a
length and sub-index, then alternates between the encoded value and the raw
word for decoding. The combined case does both. Optimizers may inline,
simplify or vectorize the work. These numbers measure a complete loop, and
cannot be divided into costs for individual calls.

Go uses the original engine/page package with CGO off. The C++17 caller uses
g++ -O3 and the generated header. The Rust caller links a separate optimized
rlib using rustc -O without explicit LTO. Executable sizes include different
runtimes and debug metadata. Generation samples time the CLI including
loading the small selection and writing the result. The bound and plain
variants use the same small bridge function to isolate manifest processing.
No native helper execution cost is inferred from those generation samples.

### Ordinary programs

The MVCC escape and 8- and 64-element dot product controls are separate from library
mode. Each uses a Go driver that is also transpiled by Goany. A native timer
calls the generated workload twice in the same process, discarding the first
call. The second must return the same result. Each measured call processes
524,299 inputs. The incomplete final period makes the checksum sensitive to
the seed. Escape includes key construction and reading each output byte.
Dot initializes both vectors from the runtime seed. Every row replaces one
element of each at rotating positions. The first operand also adds the
traversal number so revisiting a position changes its value. In the
[previous version](https://github.com/tree-db/treedb-goany/blob/4378a0d/reports/performance.md)
that operand became constant after one traversal. Compare dot timings only
within the same driver version. These updates and the reduction are
timed together. The small integers keep products, dot sums and the final
checksum exact in the common numeric range. The earlier
[fixed-position control](https://github.com/tree-db/treedb-goany/blob/04dc9d0/reports/performance.md)
varied one element in just one vector. In optimized Rust at length eight the
main loop processed multiple rows at once with no remaining vector
multiplications. Keep those measurements separate from this moving-input
workload.
JavaScript includes any remaining JIT work. One warm call does not guarantee
a steady state. C++ uses -O2 -ffp-contract=off with C++17 for dot and C++20 for
escape. For dot, rustc -O compiles the generated program as a separate rlib
linked to the timer. Rust allocations are unmeasured. The refs build
enables [Goany's existing `-optimize-refs` option](https://github.com/tree-db/goany/blob/465a93b/cmd/main.go#L40).
Both versions use generated code for the same Go driver and helper. Only
the timer and allocation probes use native harness code. The default dot
function takes vectors by value. The option makes the generated C++ function
take const references and the Rust function borrow both vectors. Go already
passes slice descriptors without copying the elements. All modes must pass
the same output checks. These comparisons measure a compiler option. The
old versus current escape controls separately measure a compiler change.

The separate rust-refs-noslp control recompiles the same generated Rust
library with `-O -C no-vectorize-slp`. The caller keeps its original flags.
This disables LLVM grouping independent scalar operations into vector
instructions. Compare it to rust-refs at both lengths. It is an experiment
on this CPU and compiler version. The normal Rust comparison still uses -O.

An extra untimed pass uses the first recorded seed. Go counts process-wide
mallocs and allocated bytes using runtime.ReadMemStats. Separate C++ probes
count ordinary scalar operator new requests, including vector storage, and
requested bytes. These measures have different coverage and exclude stack
objects. They are useful for detecting a copy in the loop. They do not measure
RSS, peak live memory, allocator overhead or JavaScript heap traffic.

### Analysis

The full run repeats the pinned direct scan, analysis including scanning, and
scoring of a prepared graph three times using Go benchmarks. Each result is
one operation. Timings include type loading where applicable. Allocation
accounting covers the Go test process, excluding child tools. The archive,
network, output serialization and native clients are outside these numbers.

The full run builds the [previous compiler](manifests/previous.txt) and runs
the same program correctness checks. On the escape workload, old and old-refs
are included in the same trial rotation as the current binaries. Use the raw
per-seed times to compare old with cpp and old-refs with cpp-refs. Only update
this pin when choosing the comparison for a new compiler change.
