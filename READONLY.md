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
