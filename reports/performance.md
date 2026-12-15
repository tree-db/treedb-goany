# Native performance review

The C++ and Rust libraries met the 1.05× Go time target on all three page
loops. The dot controls measure two input sizes and both passing modes. Byte escaping
still needs work. These are kernel and driver results on one Linux host.
They cannot establish database throughput or latency.

[Raw samples](measurements.json) · [Reproduction](../PERFORMANCE.md) ·
[Correctness](native.md)

TreeDB `b2d155005926`, Goany `002be8d981cd`,
previous `ae8d01f4099f`. AMD Ryzen 7 9700X, logical CPU 4.
Go 1.26.3, GCC 15.2.0, Rust 1.98.1 and Node 22.22.1. The host had background
load. The ranges show variability across nine interleaved trials. Ratios
are medians of per-seed ratios, which can differ from ratios of medians.

## Six exported functions

Each trial processed 16,777,216 inputs. The ID loop checks, sets and removes
file markers. The pointer loop encodes grouped values and decodes lengths
and sub-indices. The combined loop includes all six operations.
The [previous run](https://github.com/tree-db/treedb-goany/blob/a084275/reports/performance.md)
on an Intel i5-11400F also cleared the page target for both languages.
It used an earlier compiler revision and different toolchains. Compare
clients within each run. Differences between hosts cannot be attributed
to one change.

| Loop | Client | Median ns | Range ns | Time / Go |
|---|---|---:|---:|---:|
| id | go | 0.662 | 0.645–0.683 | 1.000× |
| id | cpp | 0.550 | 0.548–0.558 | 0.832× |
| id | rust | 0.414 | 0.413–0.415 | 0.627× |
| ptr | go | 2.083 | 2.082–2.087 | 1.000× |
| ptr | cpp | 1.379 | 1.378–1.386 | 0.662× |
| ptr | rust | 1.485 | 1.484–1.486 | 0.713× |
| both | go | 2.436 | 2.436–2.437 | 1.000× |
| both | cpp | 2.340 | 2.339–2.341 | 0.961× |
| both | rust | 1.745 | 1.744–1.750 | 0.716× |

## Program controls

Each trial processed 524,299 rows. The allocation columns cover all rows of a
separate probe with the first trial's seed. Go reports heap activity and C++
reports scalar operator new requests. JavaScript and Rust allocations were unmeasured.

| Loop | Client | Median ns | Range ns | Time / Go | Allocations | Bytes |
|---|---|---:|---:|---:|---:|---:|
| escape | go | 13.288 | 13.064–13.388 | 1.000× | 524,299 | 4,194,400 |
| escape | cpp | 25.616 | 25.230–27.581 | 1.931× | 2,097,196 | 8,913,083 |
| escape | cpp-refs | 22.338 | 22.293–22.619 | 1.685× | 1,572,897 | 6,815,887 |
| escape | js | 17.928 | 17.830–18.025 | 1.351× | — | — |
| escape | old | 31.619 | 30.740–34.011 | 2.376× | 3,145,794 | 14,684,468 |
| escape | old-refs | 27.115 | 27.085–29.819 | 2.043× | 2,621,495 | 12,587,272 |
| dot | go | 19.074 | 18.933–19.222 | 1.000× | 0 | 0 |
| dot | cpp | 24.854 | 24.802–24.944 | 1.303× | 1,048,600 | 268,441,600 |
| dot | cpp-refs | 19.035 | 19.001–19.044 | 0.998× | 0 | 0 |
| dot | js | 232.361 | 232.318–233.264 | 12.180× | — | — |
| dot | rust | 38.393 | 38.256–39.717 | 2.013× | — | — |
| dot | rust-refs | 12.619 | 12.611–12.706 | 0.661× | — | — |
| dot | rust-refs-noslp | 12.622 | 12.600–12.716 | 0.661× | — | — |
| dot8 | go | 7.237 | 7.170–10.831 | 1.000× | 0 | 0 |
| dot8 | cpp | 11.542 | 11.461–11.591 | 1.595× | 1,048,600 | 33,555,200 |
| dot8 | cpp-refs | 10.082 | 10.061–10.103 | 1.393× | 0 | 0 |
| dot8 | js | 25.387 | 25.299–25.916 | 3.511× | — | — |
| dot8 | rust | 11.562 | 11.479–11.854 | 1.591× | — | — |
| dot8 | rust-refs | 7.886 | 7.866–7.987 | 1.090× | — | — |
| dot8 | rust-refs-noslp | 2.135 | 2.128–2.160 | 0.295× | — | — |

**Byte escaping.** On the first required growth of a short byte vector,
Goany reserves at least eight bytes. This removes two growth allocations
per row on the test keys. Relative to the previous compiler, the median
paired time reduction was 17.9% (9/9 trials faster) by default
and 17.6% (9/9 trials faster) with references. The latter
still took 1.68× Go time. The generated loop allocates
the input vector, destination vector and its grown storage. Evaluate buffer
reuse and slice ownership before expanding this path.

On this same host the [intermediate revision](https://github.com/tree-db/treedb-goany/blob/a35472b/reports/performance.md)
also avoided two allocations, but took 12.2% longer by default and 21.9%
longer with references than the earlier compiler in its paired run. That
version used a range insert for two bytes. The current version pushes
individual bytes for fixed batches of up to eight and reserves eight only
when that covers the entire append. Compare each revision against its own
paired baseline.

**Dot product.** The dot and dot8 rows use 64 and eight elements respectively.
All dot implementations come from the same Go input. The refs rows turn
on Goany's existing `-optimize-refs` option. Each row updates a different position in both vectors. See the protocol for
why the previous fixed-position Rust result was sensitive to optimization.
The default generated C++ function takes two vectors by value.
The C++ reference option makes both parameters const references and eliminates
the two per-row copies. With references the median paired ratio was
0.998× Go. The JavaScript loop was 12.18× Go.
On eight elements, C++ with references measured 1.393× Go and JavaScript measured 3.51× Go.
The Rust generator emits two vector clones per row by default. Its reference
mode borrows both vectors and took 1.090× and 0.661× Go time on eight and 64 elements respectively.
The separate no-SLP control took 0.295× and 0.661× Go time.
The no-SLP row changes only rustc's instruction packing pass. The earlier
Intel run found packed multiplies in the eight-element case. Compiler
and hardware differences can affect the short loop disproportionately.
JavaScript rounds operations to float32 and uses ordinary arrays. This comparison
does not isolate the cost of either choice.

## Tooling

Median CLI generation cost and generated source size, including selection and
output. The small bridge measures the manifest path separately.

| Roots | C++ | Rust |
|---|---:|---:|
| Page | 6.97 ms, 3,795 bytes | 6.85 ms, 1,907 bytes |
| Bridge | 6.87 ms, 371 bytes | 6.84 ms, 223 bytes |
| Bound bridge | 6.84 ms, 247 bytes | 6.88 ms, 166 bytes |

Generation in ordinary program mode includes loading the driver and helper.
These samples exclude compilation and execution. Rejected inputs have no
runtime baseline.

| Program | C++ | C++ refs | JS | Rust | Rust refs |
|---|---:|---:|---:|---:|---:|
| escape | 22.55 ms, 7,405 bytes | 22.57 ms, 7,419 bytes | 849.18 ms, 3,559 bytes | — | — |
| dot | 23.08 ms, 7,259 bytes | 23.04 ms, 7,287 bytes | 769.13 ms, 3,799 bytes | 29.27 ms, 4,946 bytes | 27.30 ms, 4,926 bytes |
| dot8 | 23.04 ms, 7,255 bytes | 22.71 ms, 7,283 bytes | 658.15 ms, 3,795 bytes | 27.46 ms, 4,942 bytes | 27.08 ms, 4,922 bytes |

The census includes 36,041 declarations across 110 packages. Each row is the
median of three single operations. Scan loads packages and types. Analyze
performs its own load and adds dependencies. Timings overlap, so subtracting
them would give an unreliable estimate of graph cost. Score reuses a prepared
graph. Allocated bytes are cumulative, excluding subprocesses.

| Operation | ms | Bytes | Allocations |
|---|---:|---:|---:|
| Scan | 5,554.99 | 2,536,541,952 | 26,566,395 |
| Analyze | 5,817.10 | 2,608,442,384 | 27,145,935 |
| Score | 4.86 | 209,912 | 41 |
