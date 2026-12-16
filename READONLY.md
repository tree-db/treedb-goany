# Replaying the TreeDB read-only reference

This is the Go control for [native reader qualification](https://github.com/tree-db/treedb-goany/issues/10).
It creates two closed local stores and checks them with the real Go reader.
The compiler pin records the starting point. This step does not invoke Goany.

## Run

Use Linux amd64, Go 1.26.3, Git, tar and Python 3.10 or newer.
The engine argument can be a bare repository. Only its pinned commit is read.
The output path must be new and its parent must exist.

```sh
git init --bare /tmp/readonly-input.git
git -C /tmp/readonly-input.git fetch --depth=1 https://github.com/tree-db/treedb.git \
    "$(awk '$1 == "tree-db/treedb" {print $2}' manifests/readonly.txt)"
python3 -m unittest discover -s scripts
python3 scripts/readonly/baseline.py --engine /tmp/readonly-input.git --output /tmp/readonly-check
```

The driver exports the commit into temporary storage. Go test overlays add
fixture helpers to that archive during compilation. No checkout is edited.
The Python driver publishes results only after the Go test process exits,
closes its files and passes all checks. Use a fresh path for every replay.
Remove your result directory and temporary bare repository when finished.

| Fixture | Queries | Live | Empty | Deleted or missing | Pointed values |
|---|---:|---:|---:|---:|---:|
| inline | 2,055 | 2,048 | 255 | 7 | 0 |
| mixed | 2,055 | 2,048 | 255 | 7 | 1,023 |

Both use index-resident leaves. The writer requests prefix compression for
mixed keys. The oracle verifies multi-page routing, child storage and actual
pointer flags. Each store includes binary keys and eight scans covering both
directions, full and bounded ranges, equal bounds and an open end. Results
must match an independent sorted map. Logical rows are deterministic.
Physical page IDs, store identities and segment bytes can change.

## Inputs and answers

* `manifest.json` captures both pins, the Go toolchain and native, JS/WASM
  and native test-only package lists. Both production graphs must pass
  TreeDB's dependency exclusions. On Go 1.26.3 Linux amd64 the reference
  returned 167 native packages, 160 JS/WASM packages and 136 additional
  test packages. That includes 17 and 18 TreeDB production packages respectively.
* Only pass `store/` and the temporary `root.json` to the early Rust point reader.
  The latter contains the selected user root page and exclusive page limit.
  Independent Open must use the store alone.
* Keep `expected.json` with the verifier. Point keys and values are base64.
  A missing value is null with found false. A present empty value is the
  empty string with found true. Scans use half-open bounds, null for an
  unbounded endpoint and ordered zero-based indices into the point array.
  The output contains complete owned bytes from Get. Iterator views are
  compared before advancing.

## Native control

On a reserved host, append `--measure` to the baseline command with a fresh
output path. Each `times.json` contains the first open after writing, nine
trials of 100 warm opens and nine trials of 2,055 calls each to Has and Get.
The page cache is warm even for the first open. Filesystem cold start remains
a separate experiment. Open includes locks and root checks. Close is excluded
from latency and included in Open's process-wide allocation counters.

After a warmup pass the point order for trial i is `(997*j + 73*i) % 2055`.
The first operation alternates between Has and Get. Each timer includes
one caller operation and clock overhead. Results are retained in preallocated
arrays and checked outside timing. P99 uses the nearest rank within each
trial. Mallocs and Bytes are Go runtime deltas for the whole trial. The
separate trim counters replay GetAppend with nil destination and count
the additional owned copies required by Get when capacity exceeds length.
They exclude decompression and internal scratch.

### First Go reference run

On a reserved Intel i5-11400F, pinned to logical CPU 4, with Go 1.26.3
and TreeDB `b31ad87feee15486df440552b6cf60a43eb956c3`, I ran

```sh
GOMAXPROCS=1 GOFLAGS='-p=1 -trimpath' taskset -c 4 python3 scripts/readonly/baseline.py \
    --engine /tmp/readonly-input.git --output /tmp/readonly-timed --measure
```

Times are medians of nine trial means with the range in parentheses.
P99 and per-call allocation counters are medians across the same trials.

| Store | Operation | ns per call (range) | p99 ns | allocations | bytes |
|---|---|---:|---:|---:|---:|
| Inline | Open | 96,291 (63,878–116,528) | 229,000 | 99.03 | 23,794 |
| Inline | Has | 543 (521–564) | 963 | 0 | 0 |
| Inline | Get | 574 (523–643) | 1,086 | 1.75 | 27.9 |
| Mixed | Open | 96,108 (64,461–115,710) | 175,124 | 113.02 | 24,914 |
| Mixed | Has | 1,337 (1,134–1,769) | 2,529 | 0.93 | 59.5 |
| Mixed | Get | 1,939 (1,409–2,551) | 5,336 | 2.67 | 517.6 |

First opens took 205 and 123 µs respectively. One full Get pass on the
inline fixture returned 19,696 bytes and required 1,793 capacity trims
covering all 19,696 bytes. The mixed fixture returned 466,811 bytes and
required 770 trims covering 8,443 bytes. Future comparisons must rerun
Go against the candidate's exact store bytes on the same host. Equivalent
logical fixtures can have different physical layouts.

## MVCC key codec

The MVCC replay tests the mapping between logical keys, versions and byte
ranges. It uses the two Git commits in `manifests/readonly.txt`. Git working
trees may contain unrelated changes. The driver reads the commit objects
and builds everything in a temporary directory.

In addition to the tools above, install a C++ compiler, make and Rust
1.93.1 or newer. The timed replay used rustc 1.93.1 with edition 2021.
The latency sampler calls `usize::div_ceil`, which older edition 2021
toolchains may lack. Correctness also passed with rustc 1.98.1.

Set `GOANY_REPO` to the fork, `TREEDB_REPO` to the
engine and `GOMAP_REPO` to a repository containing the three historical
commits below. Set `CPU` to an available Linux CPU on a reserved machine.
Use a new output path on each run.

```sh
python3 scripts/readonly/mvcc.py \
    --compiler "$GOANY_REPO" --engine "$TREEDB_REPO" \
    --history "$GOMAP_REPO" --cpu "$CPU" --output /tmp/mvcc-check
```

To reproduce the independent refactor, extract only the pinned input into
a new directory and apply the test patch there. It uses the validated
encoded length minus the timestamp width to avoid scanning the logical
key a second time in `AppendKeyVersionsLower`. The handwritten Rust
implementation already counts escapes once and needs no edit.

```sh
scratch=$(mktemp -d)
engine_pin=$(awk '$1 == "tree-db/treedb" {print $2}' manifests/readonly.txt)
git -C "$TREEDB_REPO" show "$engine_pin:internal/mvcckey/codec.go" > "$scratch/codec.go"
patch -d "$scratch" -p1 < scripts/readonly/mvcc/version-bound.patch
python3 scripts/readonly/mvcc.py --compiler "$GOANY_REPO" --engine "$TREEDB_REPO" \
    --change-source "$scratch/codec.go" --change-hand scripts/readonly/mvcc/hand.rs \
    --output "$scratch/results"
```

Omit `--cpu` for correctness alone. Omit `--history` to run the current
codec alone. To compare a previous Goany output on the same inputs, add
`--prior-generated /path/to/previous/current/generated.rs`. To compare
the earlier experiment's lowercase API, also pass `--prior-abi experiment`.
The driver compiles each revision in its own directory and checks its
output before timing. A compatible source refactor can be replayed with
`--change-source codec.go --change-hand hand.rs`. Supply both files and
keep the current wire format. The compiler binary must remain unchanged.
A source change must produce different generated Rust to count as an
emission test. Each revision records the Go, handwritten Rust and generated
Rust source hashes in `source.json`.

A successful replay prints `MVCC codec parity and source replay passed`.
Read `current/parity.json` for the input and output digests and
`current/source.json` for the exact function inventory. The current
corpus contains 4,441 cases exercised with two destination capacities.
All 15 public calls must agree with independent expected fields, native
Go and a separate Rust implementation. Generation runs twice and must
produce identical bytes. The driver also checks rejection of an unsupported
map result without overwriting an existing output.

| Historical Go source | Public calls | Accepted exact ranges |
|---|---:|---:|
| `18cf173b1` | 12 | Operation absent |
| `25db6252a` | 15 | 1,365 |
| `45458af74` | 15 | 1,689 |

The 324 additional successes start at a version prefix without a timestamp.
The last source must match the pinned engine codec byte for byte. See
`manifest.json` for source changes, toolchain versions and compiler hash.

### Ownership and timing

Borrowed inputs have no spare bytes visible beyond their length. Supply
a separate destination for writes. The overlapping-input probe in
`overlap-go.log` intentionally violates that assumption. The Go result can
depend on spare capacity and can panic. The Rust adapter snapshots the
overlapping key before clearing the destination. This costs one allocation
and one key-length copy for a nonempty key. The per-client overlap logs
record those costs separately from disjoint calls.

Each `bench-*.json` includes nine paired trials, seeds, order, full-output
checksums, allocation observations and timing ranges. The sparse and
clustered keys have the same nonzero bytes and three zeros in different
positions. Allocation counters run outside the timed pass. Go reports heap
size classes and Rust reports requested bytes. Any allocation on a reused
path fails the run. Growth is measured separately.

`stage_32` sizes and encodes 32 mutations with entry offsets and one copy
of each live payload into reused buffers. Batch p99 uses 8,192 individual
timings per trial. These measurements exclude admission, locks, publication
and storage I/O. Check `performance.timing_budget` in the manifest for each
median paired time ratio against the 1.05× Go budget, including batch p99.
Correctness alone does not establish performance parity.

### Replaying on a second host

Add `--keep-binaries` to the first timed run. Transfer that complete
results directory, preserving executable bits, to a different reserved
Linux host with a compatible architecture and runtime. Use the same
testbed revision. Only replay trusted local builds. The manifest hashes
detect changes during transfer but cannot authenticate the producer.

```sh
python3 scripts/readonly/mvcc.py --replay /tmp/mvcc-check \
    --cpu "$CPU" --output /tmp/mvcc-second
```

Replay runs the measured executables directly. It checks the first
hostname differs, verifies driver and executable hashes, and compares
the seeds, trial order, operation counts, output sizes, checksums, live
results and p99 sample counts. Check both host manifests for CPU details
and timing budgets. A matching replay can still exceed the time target.
Do not commit the executables.
