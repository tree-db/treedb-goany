# Native performance review

The C++ and Rust libraries met the 1.05× Go time target on all three page
loops. The dot controls measure two input sizes and both passing modes. Byte escaping
still needs work. These are kernel and driver results on one Linux host.
They cannot establish database throughput or latency.

[Raw samples](measurements.json) · [Reproduction](../PERFORMANCE.md) ·
[Correctness](native.md)

TreeDB `b2d155005926`, Goany `5c9a5604aa06`,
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
| id | go | 1.234 | 1.169–1.586 | 1.000× |
| id | cpp | 0.808 | 0.795–1.395 | 0.674× |
| id | rust | 0.668 | 0.661–0.818 | 0.544× |
| ptr | go | 4.134 | 3.638–4.893 | 1.000× |
| ptr | cpp | 3.429 | 2.942–3.977 | 0.813× |
| ptr | rust | 3.372 | 2.725–3.591 | 0.734× |
| both | go | 4.522 | 4.201–5.807 | 1.000× |
| both | cpp | 3.624 | 3.341–4.674 | 0.795× |
| both | rust | 3.096 | 3.056–4.124 | 0.722× |

## Program controls

Each trial processed 524,299 rows. The allocation columns cover all rows of a
separate probe with the first trial's seed. Go reports heap activity and C++
reports scalar operator new requests. JavaScript and Rust allocations were unmeasured.

| Loop | Client | Median ns | Range ns | Time / Go | Allocations | Bytes |
|---|---|---:|---:|---:|---:|---:|
| escape | go | 24.912 | 24.450–43.082 | 1.000× | 524,299 | 4,194,400 |
| escape | cpp | 57.731 | 53.738–91.164 | 2.210× | 2,097,196 | 8,913,083 |
| escape | cpp-refs | 44.597 | 43.393–65.947 | 1.780× | 1,572,897 | 6,815,887 |
| escape | js | 45.001 | 43.795–54.820 | 1.787× | — | — |
| escape | old | 86.082 | 83.859–90.434 | 3.416× | 3,145,794 | 14,684,468 |
| escape | old-refs | 73.840 | 71.314–117.510 | 2.940× | 2,621,495 | 12,587,272 |
| dot | go | 42.475 | 38.531–57.692 | 1.000× | 0 | 0 |
| dot | cpp | 91.544 | 79.882–99.093 | 2.078× | 1,048,600 | 268,441,600 |
| dot | cpp-refs | 47.870 | 38.432–51.430 | 1.095× | 2 | 512 |
| dot | js | 425.238 | 405.760–435.917 | 10.034× | — | — |
| dot | rust | 91.062 | 77.764–99.210 | 2.118× | — | — |
| dot | rust-refs | 42.331 | 37.628–43.729 | 0.977× | — | — |
| dot | rust-refs-noslp | 41.993 | 37.586–44.595 | 0.934× | — | — |
| dot8 | go | 7.280 | 5.910–8.529 | 1.000× | 0 | 0 |
| dot8 | cpp | 42.211 | 35.370–44.826 | 5.259× | 1,048,600 | 33,555,200 |
| dot8 | cpp-refs | 7.133 | 4.413–10.780 | 0.848× | 2 | 64 |
| dot8 | js | 55.995 | 55.111–75.962 | 7.713× | — | — |
| dot8 | rust | 35.360 | 25.767–38.478 | 4.511× | — | — |
| dot8 | rust-refs | 14.479 | 14.270–17.935 | 1.989× | — | — |
| dot8 | rust-refs-noslp | 6.310 | 4.353–6.620 | 0.744× | — | — |

**Byte escaping.** On the first required growth of a short byte vector,
Goany reserves at least eight bytes. This removes two growth allocations
per row on the test keys. Relative to the previous compiler, the median
paired time reduction was 31.8% (8/9 trials faster) by default
and 39.3% (9/9 trials faster) with references. The latter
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
1.095× Go. The JavaScript loop was 10.03× Go.
On eight elements, C++ with references measured 0.848× Go and JavaScript measured 7.71× Go.
The Rust generator emits two vector clones per row by default. Its reference
mode borrows both vectors and took 1.989× and 0.977× Go time on eight and 64 elements respectively.
The separate no-SLP control took 0.744× and 0.934× Go time.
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
| Page | 18.63 ms, 3,795 bytes | 19.80 ms, 1,907 bytes |
| Bridge | 22.41 ms, 371 bytes | 17.87 ms, 223 bytes |
| Bound bridge | 18.68 ms, 247 bytes | 17.74 ms, 166 bytes |

Generation in ordinary program mode includes loading the driver and helper.
These samples exclude compilation and execution. This run used the built-in
C++ formatter. The optional rustfmt and npx tools were on PATH. Rejected inputs have no
runtime baseline.

| Program | C++ | C++ refs | JS | Rust | Rust refs |
|---|---:|---:|---:|---:|---:|
| escape | 49.64 ms, 7,566 bytes | 61.88 ms, 7,580 bytes | 956.27 ms, 3,559 bytes | — | — |
| dot | 54.47 ms, 7,429 bytes | 53.54 ms, 7,457 bytes | 1028.23 ms, 3,826 bytes | 55.95 ms, 4,955 bytes | 62.02 ms, 4,935 bytes |
| dot8 | 63.65 ms, 7,424 bytes | 64.57 ms, 7,452 bytes | 1096.02 ms, 3,821 bytes | 71.25 ms, 4,950 bytes | 60.65 ms, 4,930 bytes |

The census includes 36,041 declarations across 110 packages. Each row is the
median of three single operations. Scan loads packages and types. Analyze
performs its own load and adds dependencies. Timings overlap, so subtracting
them would give an unreliable estimate of graph cost. Score reuses a prepared
graph. Allocated bytes are cumulative, excluding subprocesses.

| Operation | ms | Bytes | Allocations |
|---|---:|---:|---:|
| Scan | 11,670.44 | 2,536,558,288 | 26,566,254 |
| Analyze | 13,233.79 | 2,609,733,512 | 27,146,140 |
| Score | 7.65 | 209,912 | 41 |
