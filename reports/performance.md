# Native performance review

The C++ and Rust libraries met the 1.05× Go time target on all three page
loops. The dot controls measure two input sizes and both passing modes. Byte escaping
still needs work. These are kernel and driver results on one Linux host.
They cannot establish database throughput or latency.

[Raw samples](measurements.json) · [Reproduction](../PERFORMANCE.md) ·
[Correctness](native.md)

TreeDB `b2d155005926`, Goany `824a8e906bec`,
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
| id | go | 1.244 | 1.199–1.498 | 1.000× |
| id | cpp | 0.914 | 0.781–1.109 | 0.679× |
| id | rust | 0.714 | 0.651–0.739 | 0.541× |
| ptr | go | 3.613 | 3.575–3.751 | 1.000× |
| ptr | cpp | 2.988 | 2.912–3.106 | 0.824× |
| ptr | rust | 2.643 | 2.627–2.735 | 0.730× |
| both | go | 4.383 | 4.228–4.624 | 1.000× |
| both | cpp | 3.361 | 3.319–3.687 | 0.770× |
| both | rust | 3.087 | 3.057–3.308 | 0.718× |

## Program controls

Each trial processed 524,299 rows. The allocation columns cover all rows of a
separate probe with the first trial's seed. Go reports heap activity and C++
reports scalar operator new requests. JavaScript and Rust allocations were unmeasured.

| Loop | Client | Median ns | Range ns | Time / Go | Allocations | Bytes |
|---|---|---:|---:|---:|---:|---:|
| escape | go | 24.918 | 24.610–81.211 | 1.000× | 524,299 | 4,194,400 |
| escape | cpp | 56.111 | 53.847–70.233 | 2.191× | 2,097,196 | 8,913,083 |
| escape | cpp-refs | 45.236 | 44.241–54.906 | 1.798× | 1,572,897 | 6,815,887 |
| escape | js | 46.992 | 43.544–90.516 | 1.764× | — | — |
| escape | old | 90.084 | 84.300–109.881 | 3.455× | 3,145,794 | 14,684,468 |
| escape | old-refs | 73.788 | 71.891–93.110 | 2.938× | 2,621,495 | 12,587,272 |
| dot | go | 48.955 | 42.835–57.126 | 1.000× | 0 | 0 |
| dot | cpp | 90.105 | 85.797–96.084 | 1.828× | 1,048,600 | 268,441,600 |
| dot | cpp-refs | 45.620 | 42.638–48.566 | 0.913× | 2 | 512 |
| dot | js | 431.321 | 422.394–447.541 | 8.960× | — | — |
| dot | rust | 90.256 | 85.748–111.069 | 1.930× | — | — |
| dot | rust-refs | 41.996 | 40.886–48.568 | 0.896× | — | — |
| dot | rust-refs-noslp | 42.818 | 39.837–47.443 | 0.878× | — | — |
| dot8 | go | 6.046 | 5.934–6.403 | 1.000× | 0 | 0 |
| dot8 | cpp | 26.301 | 25.739–33.459 | 4.372× | 1,048,600 | 33,555,200 |
| dot8 | cpp-refs | 4.381 | 4.335–5.239 | 0.726× | 2 | 64 |
| dot8 | js | 54.409 | 54.218–56.638 | 9.042× | — | — |
| dot8 | rust | 25.721 | 25.374–32.633 | 4.319× | — | — |
| dot8 | rust-refs | 14.233 | 14.190–14.599 | 2.351× | — | — |
| dot8 | rust-refs-noslp | 4.316 | 4.275–5.191 | 0.717× | — | — |

**Byte escaping.** On the first required growth of a short byte vector,
Goany reserves at least eight bytes. This removes two growth allocations
per row on the test keys. Relative to the previous compiler, the median
paired time reduction was 37.8% (9/9 trials faster) by default
and 38.8% (9/9 trials faster) with references. The latter
still took 1.80× Go time. The generated loop allocates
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
0.913× Go. The JavaScript loop was 8.96× Go.
On eight elements, C++ with references measured 0.726× Go and JavaScript measured 9.04× Go.
The Rust generator emits two vector clones per row by default. Its reference
mode borrows both vectors and took 2.351× and 0.896× Go time on eight and 64 elements respectively.
The separate no-SLP control took 0.717× and 0.878× Go time.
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
| Page | 15.94 ms, 3,795 bytes | 15.90 ms, 1,907 bytes |
| Bridge | 16.40 ms, 371 bytes | 17.37 ms, 223 bytes |
| Bound bridge | 16.20 ms, 247 bytes | 19.53 ms, 166 bytes |

Generation in ordinary program mode includes loading the driver and helper.
These samples exclude compilation and execution. This run used the built-in
C++ formatter. The optional rustfmt and npx tools were on PATH. Rejected inputs have no
runtime baseline.

| Program | C++ | C++ refs | JS | Rust | Rust refs |
|---|---:|---:|---:|---:|---:|
| escape | 46.96 ms, 7,566 bytes | 47.60 ms, 7,580 bytes | 892.91 ms, 3,559 bytes | — | — |
| dot | 46.03 ms, 7,429 bytes | 50.01 ms, 7,457 bytes | 947.29 ms, 3,826 bytes | 67.98 ms, 4,955 bytes | 67.12 ms, 4,935 bytes |
| dot8 | 53.59 ms, 7,424 bytes | 45.55 ms, 7,452 bytes | 940.42 ms, 3,821 bytes | 53.01 ms, 4,950 bytes | 54.91 ms, 4,930 bytes |

The census includes 36,041 declarations across 110 packages. Each row is the
median of three single operations. Scan loads packages and types. Analyze
performs its own load and adds dependencies. Timings overlap, so subtracting
them would give an unreliable estimate of graph cost. Score reuses a prepared
graph. Allocated bytes are cumulative, excluding subprocesses.

| Operation | ms | Bytes | Allocations |
|---|---:|---:|---:|
| Scan | 12,047.21 | 2,535,616,936 | 26,566,445 |
| Analyze | 11,768.92 | 2,609,708,328 | 27,146,170 |
| Score | 8.04 | 209,912 | 41 |
