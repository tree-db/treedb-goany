# Native performance review

The C++ and Rust libraries met the 1.05× Go time target on all three page
loops. Read-only vector references brought C++ dot close to Go. Byte escaping
still needs work. These are kernel and driver results on one Linux host.
They cannot establish database throughput or latency.

[Raw samples](measurements.json) · [Reproduction](../PERFORMANCE.md) ·
[Correctness](native.md)

TreeDB `b2d155005926`, Goany `ae94a43d6860`,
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
| id | go | 1.363 | 1.171–1.571 | 1.000× |
| id | cpp | 0.885 | 0.784–1.145 | 0.669× |
| id | rust | 0.695 | 0.651–0.855 | 0.529× |
| ptr | go | 3.800 | 3.576–5.481 | 1.000× |
| ptr | cpp | 2.954 | 2.896–3.886 | 0.801× |
| ptr | rust | 2.636 | 2.628–3.134 | 0.733× |
| both | go | 4.644 | 4.176–5.730 | 1.000× |
| both | cpp | 3.346 | 3.287–4.401 | 0.768× |
| both | rust | 3.147 | 3.030–4.119 | 0.726× |

## Program controls

Each trial processed 524,299 rows. The allocation columns cover all rows of a
separate probe with the first trial's seed. Go reports heap activity and C++
reports scalar operator new requests. JavaScript and Rust allocations were unmeasured.

| Loop | Client | Median ns | Range ns | Time / Go | Allocations | Bytes |
|---|---|---:|---:|---:|---:|---:|
| escape | go | 24.851 | 24.471–38.245 | 1.000× | 524,299 | 4,194,400 |
| escape | cpp | 55.429 | 54.142–79.072 | 2.195× | 2,097,196 | 8,913,083 |
| escape | cpp-refs | 47.560 | 46.191–78.283 | 1.888× | 1,572,897 | 6,815,887 |
| escape | js | 45.121 | 43.782–77.105 | 1.762× | — | — |
| escape | old | 85.143 | 83.324–111.992 | 3.377× | 3,145,794 | 14,684,468 |
| escape | old-refs | 72.334 | 70.400–92.182 | 2.877× | 2,621,495 | 12,587,272 |
| dot | go | 37.547 | 36.695–37.782 | 1.000× | 0 | 0 |
| dot | cpp | 81.266 | 79.339–88.014 | 2.194× | 1,048,600 | 268,441,600 |
| dot | cpp-refs | 37.843 | 37.129–40.891 | 1.006× | 2 | 512 |
| dot | js | 383.058 | 377.909–408.445 | 10.236× | — | — |
| dot | rust | 78.798 | 77.256–94.557 | 2.102× | — | — |
| dot | rust-refs | 37.196 | 36.534–42.326 | 0.998× | — | — |
| dot8 | go | 3.635 | 3.591–4.315 | 1.000× | 0 | 0 |
| dot8 | cpp | 27.324 | 26.687–47.228 | 7.516× | 1,048,600 | 33,555,200 |
| dot8 | cpp-refs | 3.576 | 3.007–4.257 | 0.972× | 2 | 64 |
| dot8 | js | 47.888 | 45.885–52.398 | 13.080× | — | — |
| dot8 | rust | 24.544 | 23.645–29.262 | 6.752× | — | — |
| dot8 | rust-refs | 0.877 | 0.866–0.929 | 0.241× | — | — |

**Byte escaping.** On the first required growth of a short byte vector,
Goany reserves at least eight bytes. This removes two growth allocations
per row on the test keys. Relative to the previous compiler, the median
paired time reduction was 34.7% (9/9 trials faster) by default
and 34.3% (8/9 trials faster) with references. The latter
still took 1.89× Go time. The generated loop allocates
the input vector, destination vector and its grown storage. Evaluate buffer
reuse and slice ownership before expanding this path.

**Dot product.** The dot and dot8 rows use 64 and eight elements respectively. The default generated function takes two vectors by value.
The reference option makes both parameters const references and eliminates
the two per-row copies. With references the median paired ratio was
1.006× Go. The JavaScript loop was 10.24× Go.
On eight elements, C++ with references measured 0.972× Go and JavaScript measured 13.08× Go.
The Rust generator emits two vector clones per row by default. Its reference
mode borrows both vectors and took 0.241× and 0.998× Go time on eight and 64 elements respectively.
JavaScript rounds operations to float32 and uses ordinary arrays. This comparison
does not isolate the cost of either choice.

## Tooling

Median CLI generation cost and generated source size, including selection and
output. The small bridge measures the manifest path separately.

| Roots | C++ | Rust |
|---|---:|---:|
| Page | 17.44 ms, 3,795 bytes | 16.29 ms, 1,907 bytes |
| Bridge | 16.82 ms, 371 bytes | 16.21 ms, 223 bytes |
| Bound bridge | 16.04 ms, 247 bytes | 17.59 ms, 166 bytes |

Generation in ordinary program mode includes loading the driver and helper.
These samples exclude compilation and execution. Rejected inputs have no
runtime baseline.

| Program | C++ | C++ refs | JS | Rust | Rust refs |
|---|---:|---:|---:|---:|---:|
| escape | 45.14 ms, 7,354 bytes | 46.51 ms, 7,368 bytes | 948.27 ms, 3,559 bytes | — | — |
| dot | 45.19 ms, 7,111 bytes | 43.71 ms, 7,139 bytes | 940.10 ms, 3,707 bytes | 63.76 ms, 4,067 bytes | 60.64 ms, 4,047 bytes |
| dot8 | 43.37 ms, 7,109 bytes | 44.30 ms, 7,137 bytes | 889.38 ms, 3,705 bytes | 50.69 ms, 4,065 bytes | 50.41 ms, 4,045 bytes |

The census includes 36,041 declarations across 110 packages. Each row is the
median of three single operations. Scan loads packages and types. Analyze
performs its own load and adds dependencies. Timings overlap, so subtracting
them would give an unreliable estimate of graph cost. Score reuses a prepared
graph. Allocated bytes are cumulative, excluding subprocesses.

| Operation | ms | Bytes | Allocations |
|---|---:|---:|---:|
| Scan | 11,164.90 | 2,536,581,872 | 26,566,384 |
| Analyze | 11,182.34 | 2,609,499,920 | 27,146,067 |
| Score | 7.90 | 209,912 | 41 |
