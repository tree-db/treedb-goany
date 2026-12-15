# Native performance review

The C++ and Rust libraries met the 1.05× Go time target on all three page
loops. Read-only vector references brought C++ dot close to Go. Byte escaping
still needs work. These are kernel and driver results on one Linux host.
They cannot establish database throughput or latency.

[Raw samples](measurements.json) · [Reproduction](../PERFORMANCE.md) ·
[Correctness](native.md)

TreeDB `b2d155005926`, Goany `3734d598ea0f`,
previous `ae8d01f4099f`. Intel Core i5-11400F, logical CPU 4.
Go 1.26.3, GCC 11.4, Rust 1.92.0 and Node 22.15.0. The host had background
load. The ranges show variability across nine interleaved trials. Ratios
are medians of per-seed ratios, which can differ from ratios of medians.

## Six exported functions

Each trial processed 16,777,216 inputs. The ID loop checks, sets and removes
file markers. The pointer loop encodes grouped values and decodes lengths
and sub-indices. The combined loop includes all six operations. In the first
run on the previous compiler, all six native ratios also cleared the target.
Optimized Rust linked the separate library without explicit LTO. No page
function symbols remained in that first caller binary.

| Loop | Client | Median ns | Range ns | Time / Go |
|---|---|---:|---:|---:|
| id | go | 1.181 | 1.150–1.411 | 1.000× |
| id | cpp | 0.784 | 0.781–0.901 | 0.674× |
| id | rust | 0.651 | 0.649–0.732 | 0.552× |
| ptr | go | 3.575 | 3.572–3.631 | 1.000× |
| ptr | cpp | 2.902 | 2.894–3.123 | 0.811× |
| ptr | rust | 2.633 | 2.620–2.869 | 0.735× |
| both | go | 4.533 | 4.190–5.121 | 1.000× |
| both | cpp | 3.481 | 3.281–3.995 | 0.766× |
| both | rust | 3.349 | 3.015–3.755 | 0.716× |

## Program controls

Each trial processed 524,299 rows. The allocation columns cover all rows of a
separate probe with the first trial's seed. Go reports heap activity and C++
reports scalar operator new requests. JavaScript allocations were unmeasured.

| Loop | Client | Median ns | Range ns | Time / Go | Allocations | Bytes |
|---|---|---:|---:|---:|---:|---:|
| escape | go | 30.571 | 24.400–43.425 | 1.000× | 524,299 | 4,194,400 |
| escape | cpp | 61.616 | 55.725–96.552 | 2.144× | 2,097,196 | 8,913,083 |
| escape | cpp-refs | 53.483 | 46.738–79.235 | 1.881× | 1,572,897 | 6,815,887 |
| escape | js | 44.536 | 42.856–77.313 | 1.724× | — | — |
| escape | old | 89.044 | 83.572–136.723 | 3.312× | 3,145,794 | 14,684,468 |
| escape | old-refs | 72.853 | 71.771–122.729 | 2.866× | 2,621,495 | 12,587,272 |
| dot | go | 37.505 | 37.024–43.035 | 1.000× | 0 | 0 |
| dot | cpp | 83.936 | 80.425–92.267 | 2.183× | 1,048,600 | 268,441,600 |
| dot | cpp-refs | 37.032 | 36.779–44.122 | 0.988× | 2 | 512 |
| dot | js | 382.751 | 380.608–392.828 | 10.289× | — | — |
| dot8 | go | 3.655 | 3.527–6.058 | 1.000× | 0 | 0 |
| dot8 | cpp | 27.170 | 26.505–36.847 | 7.309× | 1,048,600 | 33,555,200 |
| dot8 | cpp-refs | 3.516 | 2.788–3.783 | 0.845× | 2 | 64 |
| dot8 | js | 49.167 | 46.678–58.455 | 12.907× | — | — |

**Byte escaping.** On the first required growth of a short byte vector,
Goany reserves at least eight bytes. This removes two growth allocations
per row on the test keys. Relative to the previous compiler, the median
paired time reduction was 35.1% (9/9 trials faster) by default
and 32.6% (7/9 trials faster) with references. The latter
still took 1.88× Go time. The generated loop allocates
the input vector, destination vector and its grown storage. Evaluate buffer
reuse and slice ownership before expanding this path.

**Dot product.** The dot and dot8 rows use 64 and eight elements respectively. The default generated function takes two vectors by value.
The reference option makes both parameters const references and eliminates
the two per-row copies. With references the median paired ratio was
0.988× Go. The JavaScript loop was 10.29× Go.
On eight elements, C++ with references measured 0.845× Go and JavaScript measured 12.91× Go.
JavaScript rounds operations to float32 and uses ordinary arrays. This comparison
does not isolate the cost of either choice.

## Tooling

Median CLI generation cost and generated source size, including selection and
output. The small bridge measures the manifest path separately.

| Roots | C++ | Rust |
|---|---:|---:|
| Page | 14.72 ms, 3,795 bytes | 14.52 ms, 1,907 bytes |
| Bridge | 15.07 ms, 371 bytes | 14.53 ms, 223 bytes |
| Bound bridge | 15.07 ms, 247 bytes | 14.79 ms, 166 bytes |

Generation in ordinary program mode includes loading the driver and helper.
These samples exclude compilation and execution. Rejected inputs have no
runtime baseline.

| Program | C++ | C++ refs | JS |
|---|---:|---:|---:|
| escape | 42.28 ms, 7,354 bytes | 42.73 ms, 7,368 bytes | 889.57 ms, 3,559 bytes |
| dot | 48.28 ms, 7,111 bytes | 44.15 ms, 7,139 bytes | 982.53 ms, 3,707 bytes |
| dot8 | 43.90 ms, 7,109 bytes | 55.31 ms, 7,137 bytes | 943.44 ms, 3,705 bytes |

The census includes 36,041 declarations across 110 packages. Each row is the
median of three single operations. Scan loads packages and types. Analyze
performs its own load and adds dependencies. Timings overlap, so subtracting
them would give an unreliable estimate of graph cost. Score reuses a prepared
graph. Allocated bytes are cumulative, excluding subprocesses.

| Operation | ms | Bytes | Allocations |
|---|---:|---:|---:|
| Scan | 12,418.20 | 2,536,588,016 | 26,566,425 |
| Analyze | 11,191.56 | 2,609,729,528 | 27,146,175 |
| Score | 7.10 | 209,912 | 41 |
