# Native performance review

The C++ and Rust libraries met the 1.05× Go time target on all three page
loops. The dot controls measure two input sizes and both passing modes. Byte escaping
still needs work. These are kernel and driver results on one Linux host.
They cannot establish database throughput or latency.

[Raw samples](measurements.json) · [Reproduction](../PERFORMANCE.md) ·
[Correctness](native.md)

TreeDB `b2d155005926`, Goany `a5bede8886bb`,
previous `ae8d01f4099f`. Intel Core Ultra 5 225F, logical CPU 4.
Go 1.26.3, GCC 15.2.0, Rust 1.93.1 and Node 22.15.0. The host had background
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
| id | go | 0.691 | 0.690–0.693 | 1.000× |
| id | cpp | 0.493 | 0.493–0.493 | 0.714× |
| id | rust | 0.407 | 0.406–0.414 | 0.589× |
| ptr | go | 2.386 | 2.384–2.387 | 1.000× |
| ptr | cpp | 1.550 | 1.541–1.566 | 0.649× |
| ptr | rust | 1.783 | 1.782–1.785 | 0.748× |
| both | go | 2.769 | 2.768–2.792 | 1.000× |
| both | cpp | 2.368 | 2.367–2.369 | 0.855× |
| both | rust | 1.850 | 1.849–1.853 | 0.668× |

## Program controls

Each trial processed 524,299 rows. The allocation columns cover all rows of a
separate probe with the first trial's seed. Go reports heap activity and C++
reports scalar operator new requests. JavaScript and Rust allocations were unmeasured.

| Loop | Client | Median ns | Range ns | Time / Go | Allocations | Bytes |
|---|---|---:|---:|---:|---:|---:|
| escape | go | 13.358 | 13.263–13.791 | 1.000× | 524,299 | 4,194,400 |
| escape | cpp | 31.446 | 31.313–31.989 | 2.353× | 2,097,196 | 8,913,083 |
| escape | cpp-refs | 26.026 | 25.774–26.421 | 1.952× | 1,572,897 | 6,815,887 |
| escape | js | 23.350 | 23.225–24.129 | 1.751× | — | — |
| escape | old | 39.316 | 39.107–39.896 | 2.950× | 3,145,794 | 14,684,468 |
| escape | old-refs | 35.176 | 34.538–35.620 | 2.644× | 2,621,495 | 12,587,272 |
| dot | go | 14.573 | 14.556–18.090 | 1.000× | 0 | 0 |
| dot | cpp | 26.602 | 26.593–26.872 | 1.826× | 1,048,600 | 268,441,600 |
| dot | cpp-refs | 21.440 | 21.430–21.448 | 1.471× | 0 | 0 |
| dot | js | 375.243 | 375.058–375.766 | 25.753× | — | — |
| dot | rust | 40.338 | 40.277–40.377 | 2.767× | — | — |
| dot | rust-refs | 13.848 | 13.817–13.919 | 0.949× | — | — |
| dot | rust-refs-noslp | 13.830 | 13.816–13.882 | 0.949× | — | — |
| dot8 | go | 2.696 | 2.679–2.700 | 1.000× | 0 | 0 |
| dot8 | cpp | 12.871 | 12.867–12.930 | 4.776× | 1,048,600 | 33,555,200 |
| dot8 | cpp-refs | 12.760 | 12.757–12.764 | 4.735× | 0 | 0 |
| dot8 | js | 37.078 | 37.000–37.318 | 13.781× | — | — |
| dot8 | rust | 13.048 | 13.025–16.517 | 4.844× | — | — |
| dot8 | rust-refs | 9.429 | 9.412–9.554 | 3.506× | — | — |
| dot8 | rust-refs-noslp | 1.679 | 1.658–1.720 | 0.622× | — | — |

**Byte escaping.** On the first required growth of a short byte vector,
Goany reserves at least eight bytes. This removes two growth allocations
per row on the test keys. Relative to the previous compiler, the median
paired time reduction was 19.9% (9/9 trials faster) by default
and 25.6% (9/9 trials faster) with references. The latter
still took 1.95× Go time. The generated loop allocates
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
1.471× Go. The JavaScript loop was 25.75× Go.
On eight elements, C++ with references measured 4.735× Go and JavaScript measured 13.78× Go.
The Rust generator emits two vector clones per row by default. Its reference
mode borrows both vectors and took 3.506× and 0.949× Go time on eight and 64 elements respectively.
The separate no-SLP control took 0.622× and 0.949× Go time.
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
| Page | 8.89 ms, 3,795 bytes | 8.93 ms, 1,907 bytes |
| Bridge | 8.99 ms, 371 bytes | 8.94 ms, 223 bytes |
| Bound bridge | 8.88 ms, 247 bytes | 8.92 ms, 166 bytes |

Generation in ordinary program mode includes loading the driver and helper.
These samples exclude compilation and execution. This run used the built-in
C++ formatter. Neither rustfmt nor npx was available for optional formatting,
so JavaScript and Rust generation times exclude those tools. Rejected inputs have no
runtime baseline.

| Program | C++ | C++ refs | JS | Rust | Rust refs |
|---|---:|---:|---:|---:|---:|
| escape | 27.10 ms, 7,405 bytes | 27.19 ms, 7,419 bytes | 25.85 ms, 3,498 bytes | — | — |
| dot | 27.35 ms, 7,259 bytes | 27.40 ms, 7,287 bytes | 26.08 ms, 3,715 bytes | 26.31 ms, 4,277 bytes | 26.26 ms, 4,257 bytes |
| dot8 | 27.31 ms, 7,255 bytes | 27.51 ms, 7,283 bytes | 26.07 ms, 3,711 bytes | 26.10 ms, 4,273 bytes | 26.23 ms, 4,253 bytes |

The census includes 36,041 declarations across 110 packages. Each row is the
median of three single operations. Scan loads packages and types. Analyze
performs its own load and adds dependencies. Timings overlap, so subtracting
them would give an unreliable estimate of graph cost. Score reuses a prepared
graph. Allocated bytes are cumulative, excluding subprocesses.

| Operation | ms | Bytes | Allocations |
|---|---:|---:|---:|
| Scan | 6,458.43 | 2,535,559,408 | 26,566,278 |
| Analyze | 6,443.09 | 2,609,817,816 | 27,146,010 |
| Score | 5.03 | 209,912 | 41 |
