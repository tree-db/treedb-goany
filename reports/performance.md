# Native performance review

The C++ and Rust libraries met the 1.05× Go time target on all three page
loops. The dot controls measure two input sizes and both passing modes. Byte escaping
still needs work. These are kernel and driver results on one Linux host.
They cannot establish database throughput or latency.

[Raw samples](measurements.json) · [Reproduction](../PERFORMANCE.md) ·
[Correctness](native.md)

TreeDB `b2d155005926`, Goany `c7078561833c`,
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
| id | go | 1.196 | 1.151–1.947 | 1.000× |
| id | cpp | 0.810 | 0.785–0.915 | 0.681× |
| id | rust | 0.665 | 0.649–0.740 | 0.563× |
| ptr | go | 3.900 | 3.786–4.069 | 1.000× |
| ptr | cpp | 3.188 | 3.017–3.464 | 0.832× |
| ptr | rust | 2.871 | 2.819–2.986 | 0.738× |
| both | go | 4.840 | 4.556–5.253 | 1.000× |
| both | cpp | 3.724 | 3.398–4.210 | 0.790× |
| both | rust | 3.512 | 3.065–3.634 | 0.729× |

## Program controls

Each trial processed 524,299 rows. The allocation columns cover all rows of a
separate probe with the first trial's seed. Go reports heap activity and C++
reports scalar operator new requests. JavaScript and Rust allocations were unmeasured.

| Loop | Client | Median ns | Range ns | Time / Go | Allocations | Bytes |
|---|---|---:|---:|---:|---:|---:|
| escape | go | 24.631 | 24.352–25.012 | 1.000× | 524,299 | 4,194,400 |
| escape | cpp | 53.413 | 53.219–53.831 | 2.176× | 2,097,196 | 8,913,083 |
| escape | cpp-refs | 43.799 | 43.279–46.737 | 1.785× | 1,572,897 | 6,815,887 |
| escape | js | 43.510 | 43.203–44.493 | 1.772× | — | — |
| escape | old | 83.549 | 82.218–84.095 | 3.391× | 3,145,794 | 14,684,468 |
| escape | old-refs | 71.431 | 70.908–72.509 | 2.898× | 2,621,495 | 12,587,272 |
| dot | go | 38.563 | 37.741–57.783 | 1.000× | 0 | 0 |
| dot | cpp | 82.074 | 79.815–94.895 | 2.099× | 1,048,600 | 268,441,600 |
| dot | cpp-refs | 38.409 | 37.886–55.681 | 0.998× | 2 | 512 |
| dot | js | 417.626 | 393.262–468.632 | 10.354× | — | — |
| dot | rust | 79.246 | 77.848–101.130 | 2.047× | — | — |
| dot | rust-refs | 37.918 | 37.660–50.004 | 0.986× | — | — |
| dot | rust-refs-noslp | 38.176 | 37.418–50.375 | 0.988× | — | — |
| dot8 | go | 6.051 | 5.643–6.694 | 1.000× | 0 | 0 |
| dot8 | cpp | 26.201 | 25.846–38.988 | 4.354× | 1,048,600 | 33,555,200 |
| dot8 | cpp-refs | 4.391 | 4.310–5.454 | 0.734× | 2 | 64 |
| dot8 | js | 54.209 | 53.594–57.507 | 9.006× | — | — |
| dot8 | rust | 26.017 | 25.401–29.533 | 4.247× | — | — |
| dot8 | rust-refs | 14.100 | 13.973–14.261 | 2.327× | — | — |
| dot8 | rust-refs-noslp | 4.308 | 4.240–4.351 | 0.716× | — | — |

**Byte escaping.** On the first required growth of a short byte vector,
Goany reserves at least eight bytes. This removes two growth allocations
per row on the test keys. Relative to the previous compiler, the median
paired time reduction was 35.8% (9/9 trials faster) by default
and 38.4% (9/9 trials faster) with references. The latter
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
0.998× Go. The JavaScript loop was 10.35× Go.
On eight elements, C++ with references measured 0.734× Go and JavaScript measured 9.01× Go.
The Rust generator emits two vector clones per row by default. Its reference
mode borrows both vectors and took 2.327× and 0.986× Go time on eight and 64 elements respectively.
The separate no-SLP control took 0.716× and 0.988× Go time.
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
| Page | 15.21 ms, 3,795 bytes | 15.44 ms, 1,907 bytes |
| Bridge | 16.34 ms, 371 bytes | 15.11 ms, 223 bytes |
| Bound bridge | 15.36 ms, 247 bytes | 15.60 ms, 166 bytes |

Generation in ordinary program mode includes loading the driver and helper.
These samples exclude compilation and execution. This run used the built-in
C++ formatter. The optional rustfmt and npx tools were on PATH. Rejected inputs have no
runtime baseline.

| Program | C++ | C++ refs | JS | Rust | Rust refs |
|---|---:|---:|---:|---:|---:|
| escape | 43.22 ms, 7,566 bytes | 43.51 ms, 7,580 bytes | 874.35 ms, 3,559 bytes | — | — |
| dot | 44.47 ms, 7,429 bytes | 43.74 ms, 7,457 bytes | 867.17 ms, 3,826 bytes | 51.02 ms, 4,955 bytes | 52.34 ms, 4,935 bytes |
| dot8 | 46.03 ms, 7,424 bytes | 43.85 ms, 7,452 bytes | 889.86 ms, 3,821 bytes | 51.32 ms, 4,950 bytes | 51.10 ms, 4,930 bytes |

The census includes 36,041 declarations across 110 packages. Each row is the
median of three single operations. Scan loads packages and types. Analyze
performs its own load and adds dependencies. Timings overlap, so subtracting
them would give an unreliable estimate of graph cost. Score reuses a prepared
graph. Allocated bytes are cumulative, excluding subprocesses.

| Operation | ms | Bytes | Allocations |
|---|---:|---:|---:|
| Scan | 11,202.85 | 2,535,523,912 | 26,566,362 |
| Analyze | 10,711.06 | 2,608,962,600 | 27,146,162 |
| Score | 7.09 | 209,912 | 41 |
