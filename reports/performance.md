# Native performance review

The C++ and Rust libraries met the 1.05× Go time target on all three page
loops. The dot controls measure two input sizes and both passing modes. Byte escaping
still needs work. These are kernel and driver results on one Linux host.
They cannot establish database throughput or latency.

[Raw samples](measurements.json) · [Reproduction](../PERFORMANCE.md) ·
[Correctness](native.md)

TreeDB `b2d155005926`, Goany `1a6f16a0620f`,
previous `ae8d01f4099f`. Intel Core i5-11400F, logical CPU 4.
Go 1.26.3, GCC 11.4.0, Rust 1.92.0 and Node 22.15.0. The host had background
load. The ranges show variability across nine interleaved trials. Ratios
are medians of per-seed ratios, which can differ from ratios of medians.

## Six exported functions

Each trial processed 16,777,216 inputs. The ID loop checks, sets and removes
file markers. The pointer loop encodes grouped values and decodes lengths
and sub-indices. The combined loop includes all six operations.
The [previous run](https://github.com/tree-db/treedb-goany/blob/4378a0d/reports/performance.md)
on an Intel Core Ultra 5 225F also cleared the page target for both languages.
It used an earlier compiler revision and different toolchains. Compare
clients within each run. Differences between hosts cannot be attributed
to one change.

| Loop | Client | Median ns | Range ns | Time / Go |
|---|---|---:|---:|---:|
| id | go | 1.290 | 1.167–1.694 | 1.000× |
| id | cpp | 0.860 | 0.788–1.146 | 0.677× |
| id | rust | 0.662 | 0.654–0.837 | 0.549× |
| ptr | go | 3.821 | 3.670–4.044 | 1.000× |
| ptr | cpp | 3.047 | 2.954–3.243 | 0.780× |
| ptr | rust | 2.798 | 2.667–2.993 | 0.710× |
| both | go | 4.457 | 4.248–7.907 | 1.000× |
| both | cpp | 3.744 | 3.303–6.250 | 0.790× |
| both | rust | 3.283 | 3.111–6.100 | 0.723× |

## Program controls

Each trial processed 524,299 rows. The allocation columns cover all rows of a
separate probe with the first trial's seed. Go reports heap activity and C++
reports scalar operator new requests. JavaScript and Rust allocations were unmeasured.

| Loop | Client | Median ns | Range ns | Time / Go | Allocations | Bytes |
|---|---|---:|---:|---:|---:|---:|
| escape | go | 28.654 | 24.785–42.510 | 1.000× | 524,299 | 4,194,400 |
| escape | cpp | 68.146 | 54.111–89.696 | 2.116× | 2,097,196 | 8,913,083 |
| escape | cpp-refs | 46.401 | 44.239–75.496 | 1.782× | 1,572,897 | 6,815,887 |
| escape | js | 46.983 | 43.641–76.440 | 1.767× | — | — |
| escape | old | 85.487 | 83.094–135.962 | 3.287× | 3,145,794 | 14,684,468 |
| escape | old-refs | 92.702 | 71.100–104.204 | 2.793× | 2,621,495 | 12,587,272 |
| dot | go | 38.698 | 38.144–40.714 | 1.000× | 0 | 0 |
| dot | cpp | 80.412 | 79.310–87.308 | 2.073× | 1,048,600 | 268,441,600 |
| dot | cpp-refs | 38.303 | 37.872–44.252 | 0.999× | 2 | 512 |
| dot | js | 398.149 | 395.350–489.091 | 10.294× | — | — |
| dot | rust | 79.275 | 77.021–83.631 | 2.056× | — | — |
| dot | rust-refs | 39.078 | 37.568–40.649 | 0.983× | — | — |
| dot | rust-refs-noslp | 38.294 | 37.660–40.671 | 0.986× | — | — |
| dot8 | go | 6.010 | 5.751–6.341 | 1.000× | 0 | 0 |
| dot8 | cpp | 26.246 | 26.014–26.683 | 4.408× | 1,048,600 | 33,555,200 |
| dot8 | cpp-refs | 4.403 | 4.297–4.511 | 0.730× | 2 | 64 |
| dot8 | js | 54.675 | 54.084–55.200 | 9.123× | — | — |
| dot8 | rust | 26.252 | 25.814–28.107 | 4.428× | — | — |
| dot8 | rust-refs | 14.179 | 13.957–14.467 | 2.359× | — | — |
| dot8 | rust-refs-noslp | 4.329 | 4.263–4.358 | 0.720× | — | — |

**Byte escaping.** On the first required growth of a short byte vector,
Goany reserves at least eight bytes. This removes two growth allocations
per row on the test keys. Relative to the previous compiler, the median
paired time reduction was 35.2% (8/9 trials faster) by default
and 36.0% (9/9 trials faster) with references. The latter
still took 1.78× Go time. The generated loop allocates
the input vector, destination vector and its grown storage. Evaluate buffer
reuse and slice ownership before expanding this path.

On a Ryzen 7 9700X the [intermediate revision](https://github.com/tree-db/treedb-goany/blob/a35472b/reports/performance.md)
also avoided two allocations, but took 12.2% longer by default and 21.9%
longer with references than the earlier compiler in its paired run. That
version used a range insert for two bytes. The current version pushes
individual bytes for fixed batches of up to eight and reserves eight only
when that covers the entire append. The [Ryzen follow-up](https://github.com/tree-db/treedb-goany/blob/6223bd7/reports/performance.md)
cut paired time by 17.9% by default and 17.6% with references. Both
native libraries also met the page target on that machine. Compare
each revision against its own paired baseline.

**Dot product.** The dot and dot8 rows use 64 and eight elements respectively.
All dot implementations come from the same Go input. The refs rows turn
on Goany's existing `-optimize-refs` option. Every revisit changes the value at each rotating position in both vectors.
The test instruments the timed driver for ten traversals of each width and seed.
See the [protocol](../PERFORMANCE.md) for the earlier input patterns.
Those dot timings used a different workload.
The default generated C++ function takes two vectors by value.
The C++ reference option makes both parameters const references and eliminates
the two per-row copies. With references the median paired ratio was
0.999× Go. The JavaScript loop was 10.29× Go.
On eight elements, C++ with references measured 0.730× Go and JavaScript measured 9.12× Go.
The Rust generator emits two vector clones per row by default. Its reference
mode borrows both vectors and took 2.359× and 0.983× Go time on eight and 64 elements respectively.
The separate no-SLP control took 0.720× and 0.986× Go time.
The no-SLP row changes only rustc's instruction packing pass. The earlier
Intel run found packed multiplies in the eight-element case. Compiler
and hardware differences can affect the short loop disproportionately.
JavaScript rounds operations to float32 and uses ordinary arrays. This comparison
does not isolate the cost of either choice.

**What to prioritize.** Use these tests to catch regressions in generated
code. The eight-element Rust control is sensitive to instruction packing.
It does not establish a general optimization for the dispatched TreeDB
vector path. Prioritize [MVCC key encoding](../QUALIFICATION.md) and
test destination reuse before adding more kernels.

## Tooling

Median CLI generation cost and generated source size, including selection and
output. The small bridge measures the manifest path separately.

| Roots | C++ | Rust |
|---|---:|---:|
| Page | 15.85 ms, 3,795 bytes | 18.32 ms, 1,907 bytes |
| Bridge | 15.65 ms, 371 bytes | 15.55 ms, 223 bytes |
| Bound bridge | 17.04 ms, 247 bytes | 15.47 ms, 166 bytes |

Generation in ordinary program mode includes loading the driver and helper.
These samples exclude compilation and execution. This run used the built-in
C++ formatter. The optional rustfmt and npx tools were on PATH. Rejected inputs have no
runtime baseline.

| Program | C++ | C++ refs | JS | Rust | Rust refs |
|---|---:|---:|---:|---:|---:|
| escape | 49.63 ms, 7,566 bytes | 43.66 ms, 7,580 bytes | 998.92 ms, 3,559 bytes | — | — |
| dot | 58.55 ms, 7,429 bytes | 44.92 ms, 7,457 bytes | 884.23 ms, 3,826 bytes | 53.42 ms, 4,955 bytes | 51.62 ms, 4,935 bytes |
| dot8 | 45.08 ms, 7,424 bytes | 47.18 ms, 7,452 bytes | 892.78 ms, 3,821 bytes | 53.55 ms, 4,950 bytes | 68.30 ms, 4,930 bytes |

The census includes 36,041 declarations across 110 packages. Each row is the
median of three single operations. Scan loads packages and types. Analyze
performs its own load and adds dependencies. Timings overlap, so subtracting
them would give an unreliable estimate of graph cost. Score reuses a prepared
graph. Allocated bytes are cumulative, excluding subprocesses.

| Operation | ms | Bytes | Allocations |
|---|---:|---:|---:|
| Scan | 10,302.40 | 2,537,253,952 | 26,566,431 |
| Analyze | 10,219.34 | 2,608,172,176 | 27,146,102 |
| Score | 7.70 | 209,912 | 41 |
