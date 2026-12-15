# Native performance review

The C++ and Rust libraries met the 1.05× Go time target on all three page
loops. Read-only vector references brought C++ dot close to Go. Byte escaping
still needs work. These are kernel and driver results on one Linux host.
They cannot establish database throughput or latency.

[Raw samples](measurements.json) · [Reproduction](../PERFORMANCE.md) ·
[Correctness](native.md)

TreeDB `b2d155005926`, Goany `ffc3007c4c2b`,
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
| id | go | 1.341 | 1.179–1.653 | 1.000× |
| id | cpp | 0.829 | 0.796–1.085 | 0.668× |
| id | rust | 0.685 | 0.662–0.852 | 0.530× |
| ptr | go | 3.747 | 3.621–4.528 | 1.000× |
| ptr | cpp | 3.085 | 2.960–4.158 | 0.838× |
| ptr | rust | 2.913 | 2.663–3.625 | 0.738× |
| both | go | 4.266 | 4.229–6.632 | 1.000× |
| both | cpp | 3.364 | 3.349–4.112 | 0.789× |
| both | rust | 3.096 | 3.053–3.637 | 0.727× |

## Program controls

Each trial processed 524,299 rows. The allocation columns cover all rows of a
separate probe with the first trial's seed. Go reports heap activity and C++
reports scalar operator new requests. JavaScript allocations were unmeasured.

| Loop | Client | Median ns | Range ns | Time / Go | Allocations | Bytes |
|---|---|---:|---:|---:|---:|---:|
| escape | go | 42.167 | 25.012–45.023 | 1.000× | 524,299 | 4,194,400 |
| escape | cpp | 93.168 | 55.310–97.469 | 2.191× | 2,097,196 | 8,913,083 |
| escape | cpp-refs | 76.015 | 46.919–81.344 | 1.787× | 1,572,897 | 6,815,887 |
| escape | js | 84.052 | 44.165–87.798 | 1.891× | — | — |
| escape | old | 137.633 | 83.552–145.916 | 3.209× | 3,145,794 | 14,684,468 |
| escape | old-refs | 88.705 | 72.280–124.645 | 2.756× | 2,621,495 | 12,587,272 |
| dot | go | 46.133 | 38.861–55.861 | 1.000× | 0 | 0 |
| dot | cpp | 89.458 | 84.487–93.095 | 1.958× | 1,048,600 | 268,441,600 |
| dot | cpp-refs | 44.426 | 39.602–54.316 | 0.963× | 2 | 512 |
| dot | js | 408.486 | 386.423–420.720 | 8.928× | — | — |
| dot8 | go | 3.714 | 3.627–5.637 | 1.000× | 0 | 0 |
| dot8 | cpp | 27.174 | 26.405–49.201 | 7.476× | 1,048,600 | 33,555,200 |
| dot8 | cpp-refs | 3.419 | 3.016–3.785 | 0.921× | 2 | 64 |
| dot8 | js | 51.101 | 46.630–61.023 | 13.623× | — | — |

**Byte escaping.** On the first required growth of a short byte vector,
Goany reserves at least eight bytes. This removes two growth allocations
per row on the test keys. Relative to the previous compiler, the median
paired time reduction was 32.3% (9/9 trials faster) by default
and 35.6% (9/9 trials faster) with references. The latter
still took 1.79× Go time. The generated loop allocates
the input vector, destination vector and its grown storage. Evaluate buffer
reuse and slice ownership before expanding this path.

**Dot product.** The dot and dot8 rows use 64 and eight elements respectively. The default generated function takes two vectors by value.
The reference option makes both parameters const references and eliminates
the two per-row copies. With references the median paired ratio was
0.963× Go. The JavaScript loop was 8.93× Go.
On eight elements, C++ with references measured 0.921× Go and JavaScript measured 13.62× Go.
JavaScript rounds operations to float32 and uses ordinary arrays. This comparison
does not isolate the cost of either choice.

## Tooling

Median CLI generation cost and generated source size, including selection and
output. The small bridge measures the manifest path separately.

| Roots | C++ | Rust |
|---|---:|---:|
| Page | 17.26 ms, 3,795 bytes | 17.57 ms, 1,907 bytes |
| Bridge | 17.13 ms, 371 bytes | 17.90 ms, 223 bytes |
| Bound bridge | 17.24 ms, 247 bytes | 17.01 ms, 166 bytes |

Generation in ordinary program mode includes loading the driver and helper.
These samples exclude compilation and execution. Rejected inputs have no
runtime baseline.

| Program | C++ | C++ refs | JS |
|---|---:|---:|---:|
| escape | 66.50 ms, 6,632 bytes | 49.83 ms, 6,646 bytes | 961.58 ms, 3,523 bytes |
| dot | 58.71 ms, 6,389 bytes | 49.85 ms, 6,417 bytes | 1016.35 ms, 3,641 bytes |
| dot8 | 55.65 ms, 6,387 bytes | 59.70 ms, 6,415 bytes | 960.27 ms, 3,639 bytes |

The census includes 36,041 declarations across 110 packages. Each row is the
median of three single operations. Scan loads packages and types. Analyze
performs its own load and adds dependencies. Timings overlap, so subtracting
them would give an unreliable estimate of graph cost. Score reuses a prepared
graph. Allocated bytes are cumulative, excluding subprocesses.

| Operation | ms | Bytes | Allocations |
|---|---:|---:|---:|
| Scan | 10,615.59 | 2,536,307,664 | 26,566,438 |
| Analyze | 11,698.01 | 2,608,470,288 | 27,146,186 |
| Score | 7.98 | 209,912 | 41 |
