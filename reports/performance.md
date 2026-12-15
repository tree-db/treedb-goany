# Native performance review

The C++ and Rust libraries met the 1.05× Go time target on all three page
loops. The dot controls measure two input sizes and both passing modes. Byte escaping
still needs work. These are kernel and driver results on one Linux host.
They cannot establish database throughput or latency.

[Raw samples](measurements.json) · [Reproduction](../PERFORMANCE.md) ·
[Correctness](native.md)

TreeDB `b2d155005926`, Goany `5909578a844b`,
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
| id | go | 0.652 | 0.644–0.673 | 1.000× |
| id | cpp | 0.548 | 0.548–0.549 | 0.839× |
| id | rust | 0.412 | 0.412–0.413 | 0.631× |
| ptr | go | 2.078 | 2.076–2.082 | 1.000× |
| ptr | cpp | 1.378 | 1.376–1.379 | 0.663× |
| ptr | rust | 1.483 | 1.482–1.492 | 0.714× |
| both | go | 2.430 | 2.429–2.432 | 1.000× |
| both | cpp | 2.335 | 2.334–2.336 | 0.961× |
| both | rust | 1.742 | 1.740–1.750 | 0.717× |

## Program controls

Each trial processed 524,299 rows. The allocation columns cover all rows of a
separate probe with the first trial's seed. Go reports heap activity and C++
reports scalar operator new requests. JavaScript and Rust allocations were unmeasured.

| Loop | Client | Median ns | Range ns | Time / Go | Allocations | Bytes |
|---|---|---:|---:|---:|---:|---:|
| escape | go | 13.261 | 13.101–13.607 | 1.000× | 524,299 | 4,194,400 |
| escape | cpp | 34.583 | 34.438–34.634 | 2.608× | 2,097,196 | 8,913,083 |
| escape | cpp-refs | 33.058 | 32.959–33.080 | 2.491× | 1,572,897 | 6,815,887 |
| escape | js | 17.912 | 17.812–18.011 | 1.348× | — | — |
| escape | old | 30.741 | 30.673–35.952 | 2.344× | 3,145,794 | 14,684,468 |
| escape | old-refs | 27.053 | 27.034–30.660 | 2.065× | 2,621,495 | 12,587,272 |
| dot | go | 19.025 | 18.924–19.097 | 1.000× | 0 | 0 |
| dot | cpp | 24.703 | 24.692–24.755 | 1.299× | 1,048,600 | 268,441,600 |
| dot | cpp-refs | 18.940 | 18.901–18.943 | 0.995× | 0 | 0 |
| dot | js | 231.455 | 231.306–232.079 | 12.168× | — | — |
| dot | rust | 38.256 | 38.139–39.538 | 2.019× | — | — |
| dot | rust-refs | 12.557 | 12.531–12.593 | 0.659× | — | — |
| dot | rust-refs-noslp | 12.552 | 12.537–12.570 | 0.660× | — | — |
| dot8 | go | 7.565 | 7.107–10.783 | 1.000× | 0 | 0 |
| dot8 | cpp | 11.522 | 11.454–11.538 | 1.525× | 1,048,600 | 33,555,200 |
| dot8 | cpp-refs | 10.041 | 10.011–10.057 | 1.328× | 0 | 0 |
| dot8 | js | 25.251 | 25.136–25.576 | 3.327× | — | — |
| dot8 | rust | 11.549 | 11.424–11.598 | 1.528× | — | — |
| dot8 | rust-refs | 7.861 | 7.841–7.902 | 1.038× | — | — |
| dot8 | rust-refs-noslp | 2.125 | 2.119–2.144 | 0.281× | — | — |

**Byte escaping.** On the first required growth of a short byte vector,
Goany reserves at least eight bytes. This removes two growth allocations
per row on the test keys. Relative to the previous compiler, the median
paired time increased by 12.2% (3/9 trials faster) by default
and 21.9% (0/9 trials faster) with references. The latter
still took 2.49× Go time. The generated loop allocates
the input vector, destination vector and its grown storage. Evaluate buffer
reuse and slice ownership before expanding this path.

**Dot product.** The dot and dot8 rows use 64 and eight elements respectively.
All dot implementations come from the same Go input. The refs rows turn
on Goany's existing `-optimize-refs` option. Each row updates a different position in both vectors. See the protocol for
why the previous fixed-position Rust result was sensitive to optimization.
The default generated C++ function takes two vectors by value.
The C++ reference option makes both parameters const references and eliminates
the two per-row copies. With references the median paired ratio was
0.995× Go. The JavaScript loop was 12.17× Go.
On eight elements, C++ with references measured 1.328× Go and JavaScript measured 3.33× Go.
The Rust generator emits two vector clones per row by default. Its reference
mode borrows both vectors and took 1.038× and 0.659× Go time on eight and 64 elements respectively.
The separate no-SLP control took 0.281× and 0.660× Go time.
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
| Page | 6.83 ms, 3,795 bytes | 6.75 ms, 1,907 bytes |
| Bridge | 6.75 ms, 371 bytes | 6.73 ms, 223 bytes |
| Bound bridge | 6.73 ms, 247 bytes | 6.79 ms, 166 bytes |

Generation in ordinary program mode includes loading the driver and helper.
These samples exclude compilation and execution. Rejected inputs have no
runtime baseline.

| Program | C++ | C++ refs | JS | Rust | Rust refs |
|---|---:|---:|---:|---:|---:|
| escape | 22.14 ms, 7,354 bytes | 22.00 ms, 7,368 bytes | 630.60 ms, 3,559 bytes | — | — |
| dot | 22.56 ms, 7,208 bytes | 22.85 ms, 7,236 bytes | 645.13 ms, 3,799 bytes | 26.38 ms, 4,937 bytes | 26.31 ms, 4,917 bytes |
| dot8 | 22.24 ms, 7,204 bytes | 22.77 ms, 7,232 bytes | 641.64 ms, 3,795 bytes | 26.50 ms, 4,933 bytes | 26.30 ms, 4,913 bytes |

The census includes 36,041 declarations across 110 packages. Each row is the
median of three single operations. Scan loads packages and types. Analyze
performs its own load and adds dependencies. Timings overlap, so subtracting
them would give an unreliable estimate of graph cost. Score reuses a prepared
graph. Allocated bytes are cumulative, excluding subprocesses.

| Operation | ms | Bytes | Allocations |
|---|---:|---:|---:|
| Scan | 5,575.33 | 2,536,732,912 | 26,566,301 |
| Analyze | 5,980.49 | 2,607,949,816 | 27,146,057 |
| Score | 5.26 | 209,912 | 41 |
