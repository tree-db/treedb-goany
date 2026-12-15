# Native performance review

The C++ and Rust libraries met the 1.05× Go time target on all three page
loops. The dot controls measure two input sizes and both passing modes. Byte escaping
still needs work. These are kernel and driver results on one Linux host.
They cannot establish database throughput or latency.

[Raw samples](measurements.json) · [Reproduction](../PERFORMANCE.md) ·
[Correctness](native.md)

TreeDB `b2d155005926`, Goany `dabe5ef5b66c`,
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
| id | go | 1.171 | 1.140–1.212 | 1.000× |
| id | cpp | 0.792 | 0.787–0.860 | 0.674× |
| id | rust | 0.655 | 0.653–0.659 | 0.560× |
| ptr | go | 3.602 | 3.587–3.889 | 1.000× |
| ptr | cpp | 2.923 | 2.914–2.985 | 0.813× |
| ptr | rust | 2.644 | 2.633–2.789 | 0.734× |
| both | go | 4.181 | 4.148–4.213 | 1.000× |
| both | cpp | 3.304 | 3.281–3.317 | 0.790× |
| both | rust | 3.038 | 3.006–3.044 | 0.724× |

## Program controls

Each trial processed 524,299 rows. The allocation columns cover all rows of a
separate probe with the first trial's seed. Go reports heap activity and C++
reports scalar operator new requests. JavaScript and Rust allocations were unmeasured.

| Loop | Client | Median ns | Range ns | Time / Go | Allocations | Bytes |
|---|---|---:|---:|---:|---:|---:|
| escape | go | 24.622 | 24.437–24.810 | 1.000× | 524,299 | 4,194,400 |
| escape | cpp | 54.452 | 54.121–63.072 | 2.214× | 2,097,196 | 8,913,083 |
| escape | cpp-refs | 45.486 | 45.179–49.548 | 1.850× | 1,572,897 | 6,815,887 |
| escape | js | 44.708 | 43.652–53.913 | 1.818× | — | — |
| escape | old | 84.090 | 83.215–96.437 | 3.417× | 3,145,794 | 14,684,468 |
| escape | old-refs | 71.971 | 71.089–82.166 | 2.933× | 2,621,495 | 12,587,272 |
| dot | go | 48.445 | 42.647–53.531 | 1.000× | 0 | 0 |
| dot | cpp | 90.847 | 81.237–101.576 | 1.788× | 1,048,600 | 268,441,600 |
| dot | cpp-refs | 47.600 | 39.414–56.729 | 1.009× | 2 | 512 |
| dot | js | 426.832 | 408.387–447.029 | 8.571× | — | — |
| dot | rust | 94.571 | 84.621–111.704 | 1.962× | — | — |
| dot | rust-refs | 43.928 | 39.932–46.220 | 0.872× | — | — |
| dot | rust-refs-noslp | 43.017 | 40.928–46.829 | 0.879× | — | — |
| dot8 | go | 6.621 | 5.857–9.458 | 1.000× | 0 | 0 |
| dot8 | cpp | 30.189 | 27.255–43.095 | 4.556× | 1,048,600 | 33,555,200 |
| dot8 | cpp-refs | 4.810 | 4.423–6.868 | 0.733× | 2 | 64 |
| dot8 | js | 56.716 | 54.543–59.443 | 8.766× | — | — |
| dot8 | rust | 28.265 | 26.303–34.675 | 4.318× | — | — |
| dot8 | rust-refs | 14.381 | 14.140–14.968 | 2.172× | — | — |
| dot8 | rust-refs-noslp | 4.386 | 4.296–5.630 | 0.703× | — | — |

**Byte escaping.** On the first required growth of a short byte vector,
Goany reserves at least eight bytes. This removes two growth allocations
per row on the test keys. Relative to the previous compiler, the median
paired time reduction was 35.0% (9/9 trials faster) by default
and 36.6% (9/9 trials faster) with references. The latter
still took 1.85× Go time. The generated loop allocates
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
on Goany's existing `-optimize-refs` option. Each row updates a different position in both vectors. See the protocol for
why the previous fixed-position Rust result was sensitive to optimization.
The default generated C++ function takes two vectors by value.
The C++ reference option makes both parameters const references and eliminates
the two per-row copies. With references the median paired ratio was
1.009× Go. The JavaScript loop was 8.57× Go.
On eight elements, C++ with references measured 0.733× Go and JavaScript measured 8.77× Go.
The Rust generator emits two vector clones per row by default. Its reference
mode borrows both vectors and took 2.172× and 0.872× Go time on eight and 64 elements respectively.
The separate no-SLP control took 0.703× and 0.879× Go time.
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
| Page | 14.87 ms, 3,795 bytes | 15.02 ms, 1,907 bytes |
| Bridge | 14.86 ms, 371 bytes | 15.58 ms, 223 bytes |
| Bound bridge | 15.05 ms, 247 bytes | 14.98 ms, 166 bytes |

Generation in ordinary program mode includes loading the driver and helper.
These samples exclude compilation and execution. This run used the built-in
C++ formatter. The optional rustfmt and npx tools were on PATH. Rejected inputs have no
runtime baseline.

| Program | C++ | C++ refs | JS | Rust | Rust refs |
|---|---:|---:|---:|---:|---:|
| escape | 43.23 ms, 7,405 bytes | 43.66 ms, 7,419 bytes | 893.30 ms, 3,559 bytes | — | — |
| dot | 44.00 ms, 7,268 bytes | 46.70 ms, 7,296 bytes | 913.31 ms, 3,826 bytes | 54.44 ms, 4,955 bytes | 56.48 ms, 4,935 bytes |
| dot8 | 59.24 ms, 7,263 bytes | 88.58 ms, 7,291 bytes | 1163.91 ms, 3,821 bytes | 95.28 ms, 4,950 bytes | 86.40 ms, 4,930 bytes |

The census includes 36,041 declarations across 110 packages. Each row is the
median of three single operations. Scan loads packages and types. Analyze
performs its own load and adds dependencies. Timings overlap, so subtracting
them would give an unreliable estimate of graph cost. Score reuses a prepared
graph. Allocated bytes are cumulative, excluding subprocesses.

| Operation | ms | Bytes | Allocations |
|---|---:|---:|---:|
| Scan | 10,571.63 | 2,536,188,488 | 26,566,057 |
| Analyze | 11,445.18 | 2,608,840,400 | 27,146,156 |
| Score | 7.07 | 209,912 | 41 |
