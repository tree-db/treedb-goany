# Native performance review

The C++ and Rust libraries met the 1.05× Go time target on all three page
loops. The dot controls measure two input sizes and both passing modes. Byte escaping
still needs work. These are kernel and driver results on one Linux host.
They cannot establish database throughput or latency.

[Raw samples](measurements.json) · [Reproduction](../PERFORMANCE.md) ·
[Correctness](native.md)

TreeDB `b2d155005926`, Goany `36af2c4ec33f`,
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
| id | go | 1.172 | 1.107–1.211 | 1.000× |
| id | cpp | 0.783 | 0.777–0.787 | 0.670× |
| id | rust | 0.648 | 0.647–0.651 | 0.554× |
| ptr | go | 3.594 | 3.554–3.868 | 1.000× |
| ptr | cpp | 2.912 | 2.892–2.927 | 0.810× |
| ptr | rust | 2.620 | 2.597–2.647 | 0.729× |
| both | go | 4.174 | 4.151–4.848 | 1.000× |
| both | cpp | 3.358 | 3.274–3.693 | 0.798× |
| both | rust | 3.033 | 3.007–3.362 | 0.724× |

## Program controls

Each trial processed 524,299 rows. The allocation columns cover all rows of a
separate probe with the first trial's seed. Go reports heap activity and C++
reports scalar operator new requests. JavaScript and Rust allocations were unmeasured.

| Loop | Client | Median ns | Range ns | Time / Go | Allocations | Bytes |
|---|---|---:|---:|---:|---:|---:|
| escape | go | 24.335 | 24.131–27.227 | 1.000× | 524,299 | 4,194,400 |
| escape | cpp | 56.677 | 53.954–66.232 | 2.281× | 2,097,196 | 8,913,083 |
| escape | cpp-refs | 48.493 | 44.828–65.111 | 1.888× | 1,572,897 | 6,815,887 |
| escape | js | 43.764 | 42.885–69.486 | 1.797× | — | — |
| escape | old | 83.556 | 83.053–103.092 | 3.433× | 3,145,794 | 14,684,468 |
| escape | old-refs | 72.058 | 71.355–82.275 | 2.961× | 2,621,495 | 12,587,272 |
| dot | go | 38.294 | 37.702–43.736 | 1.000× | 0 | 0 |
| dot | cpp | 79.675 | 77.969–88.552 | 2.068× | 1,048,600 | 268,441,600 |
| dot | cpp-refs | 38.046 | 37.807–45.995 | 0.990× | 2 | 512 |
| dot | js | 394.845 | 391.743–416.916 | 10.285× | — | — |
| dot | rust | 77.977 | 76.705–83.709 | 2.026× | — | — |
| dot | rust-refs | 38.263 | 37.346–41.877 | 0.982× | — | — |
| dot | rust-refs-noslp | 37.533 | 36.998–41.787 | 0.977× | — | — |
| dot8 | go | 6.158 | 5.867–8.534 | 1.000× | 0 | 0 |
| dot8 | cpp | 28.456 | 26.533–34.960 | 4.449× | 1,048,600 | 33,555,200 |
| dot8 | cpp-refs | 4.947 | 4.411–7.154 | 0.778× | 2 | 64 |
| dot8 | js | 55.078 | 53.410–58.169 | 9.067× | — | — |
| dot8 | rust | 27.938 | 25.273–34.074 | 4.369× | — | — |
| dot8 | rust-refs | 14.138 | 13.970–14.479 | 2.296× | — | — |
| dot8 | rust-refs-noslp | 4.288 | 4.247–5.266 | 0.693× | — | — |

**Byte escaping.** On the first required growth of a short byte vector,
Goany reserves at least eight bytes. This removes two growth allocations
per row on the test keys. Relative to the previous compiler, the median
paired time reduction was 34.1% (9/9 trials faster) by default
and 33.0% (9/9 trials faster) with references. The latter
still took 1.89× Go time. The generated loop allocates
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
0.990× Go. The JavaScript loop was 10.29× Go.
On eight elements, C++ with references measured 0.778× Go and JavaScript measured 9.07× Go.
The Rust generator emits two vector clones per row by default. Its reference
mode borrows both vectors and took 2.296× and 0.982× Go time on eight and 64 elements respectively.
The separate no-SLP control took 0.693× and 0.977× Go time.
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
| Page | 14.64 ms, 3,795 bytes | 14.49 ms, 1,907 bytes |
| Bridge | 14.60 ms, 371 bytes | 14.29 ms, 223 bytes |
| Bound bridge | 14.49 ms, 247 bytes | 14.39 ms, 166 bytes |

Generation in ordinary program mode includes loading the driver and helper.
These samples exclude compilation and execution. This run used the built-in
C++ formatter. The optional rustfmt and npx tools were on PATH. Rejected inputs have no
runtime baseline.

| Program | C++ | C++ refs | JS | Rust | Rust refs |
|---|---:|---:|---:|---:|---:|
| escape | 42.89 ms, 7,405 bytes | 42.30 ms, 7,419 bytes | 868.37 ms, 3,559 bytes | — | — |
| dot | 43.30 ms, 7,268 bytes | 45.46 ms, 7,296 bytes | 865.58 ms, 3,826 bytes | 53.52 ms, 4,955 bytes | 49.44 ms, 4,935 bytes |
| dot8 | 57.15 ms, 7,263 bytes | 52.75 ms, 7,291 bytes | 1002.14 ms, 3,821 bytes | 49.61 ms, 4,950 bytes | 50.60 ms, 4,930 bytes |

The census includes 36,041 declarations across 110 packages. Each row is the
median of three single operations. Scan loads packages and types. Analyze
performs its own load and adds dependencies. Timings overlap, so subtracting
them would give an unreliable estimate of graph cost. Score reuses a prepared
graph. Allocated bytes are cumulative, excluding subprocesses.

| Operation | ms | Bytes | Allocations |
|---|---:|---:|---:|
| Scan | 10,585.48 | 2,537,120,440 | 26,566,495 |
| Analyze | 11,361.43 | 2,609,738,320 | 27,146,088 |
| Score | 8.04 | 209,912 | 41 |
