# Native performance review

The C++ and Rust libraries met the 1.05× Go time target on all three page
loops. Read-only vector references brought C++ dot close to Go. Byte escaping
still needs work. These are kernel and driver results on one Linux host.
They cannot establish database throughput or latency.

[Raw samples](measurements.json) · [Reproduction](../PERFORMANCE.md) ·
[Correctness](native.md)

TreeDB `b2d155005926`, Goany `b0c9ae60343b`,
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
| id | go | 1.155 | 1.132–1.185 | 1.000× |
| id | cpp | 0.786 | 0.785–0.788 | 0.680× |
| id | rust | 0.653 | 0.652–0.689 | 0.567× |
| ptr | go | 3.601 | 3.583–4.101 | 1.000× |
| ptr | cpp | 2.954 | 2.908–3.323 | 0.817× |
| ptr | rust | 2.684 | 2.631–3.078 | 0.739× |
| both | go | 4.207 | 4.176–4.642 | 1.000× |
| both | cpp | 3.323 | 3.283–3.358 | 0.787× |
| both | rust | 3.047 | 3.015–3.334 | 0.722× |

## Program controls

Each trial processed 524,299 rows. The allocation columns cover all rows of a
separate probe with the first trial's seed. Go reports heap activity and C++
reports scalar operator new requests. JavaScript allocations were unmeasured.

| Loop | Client | Median ns | Range ns | Time / Go | Allocations | Bytes |
|---|---|---:|---:|---:|---:|---:|
| escape | go | 25.410 | 24.389–43.781 | 1.000× | 524,299 | 4,194,400 |
| escape | cpp | 55.093 | 54.453–66.551 | 2.232× | 2,097,196 | 8,913,083 |
| escape | cpp-refs | 47.366 | 46.459–59.386 | 1.896× | 1,572,897 | 6,815,887 |
| escape | js | 44.380 | 43.080–118.848 | 1.767× | — | — |
| escape | old | 86.428 | 83.878–98.333 | 3.395× | 3,145,794 | 14,684,468 |
| escape | old-refs | 84.298 | 72.501–119.403 | 3.127× | 2,621,495 | 12,587,272 |
| dot | go | 37.487 | 36.837–46.779 | 1.000× | 0 | 0 |
| dot | cpp | 81.440 | 79.331–86.086 | 2.136× | 1,048,600 | 268,441,600 |
| dot | cpp-refs | 37.599 | 37.161–38.206 | 0.997× | 2 | 512 |
| dot | js | 383.336 | 378.593–387.086 | 10.119× | — | — |
| dot8 | go | 3.646 | 3.624–4.571 | 1.000× | 0 | 0 |
| dot8 | cpp | 26.569 | 26.116–40.276 | 7.295× | 1,048,600 | 33,555,200 |
| dot8 | cpp-refs | 3.269 | 2.940–5.879 | 0.892× | 2 | 64 |
| dot8 | js | 46.994 | 46.557–48.754 | 12.879× | — | — |

**Byte escaping.** On the first required growth of a short byte vector,
Goany reserves at least eight bytes. This removes two growth allocations
per row on the test keys. Relative to the previous compiler, the median
paired time reduction was 35.0% (9/9 trials faster) by default
and 42.7% (9/9 trials faster) with references. The latter
still took 1.90× Go time. The generated loop allocates
the input vector, destination vector and its grown storage. Evaluate buffer
reuse and slice ownership before expanding this path.

**Dot product.** The dot and dot8 rows use 64 and eight elements respectively. The default generated function takes two vectors by value.
The reference option makes both parameters const references and eliminates
the two per-row copies. With references the median paired ratio was
0.997× Go. The JavaScript loop was 10.12× Go.
On eight elements, C++ with references measured 0.892× Go and JavaScript measured 12.88× Go.
JavaScript rounds operations to float32 and uses ordinary arrays. This comparison
does not isolate the cost of either choice.

## Tooling

Median CLI generation cost and generated source size, including selection and
output. The small bridge measures the manifest path separately.

| Roots | C++ | Rust |
|---|---:|---:|
| Page | 14.52 ms, 3,795 bytes | 14.64 ms, 1,907 bytes |
| Bridge | 15.05 ms, 371 bytes | 14.48 ms, 223 bytes |
| Bound bridge | 14.74 ms, 247 bytes | 14.59 ms, 166 bytes |

Generation in ordinary program mode includes loading the driver and helper.
These samples exclude compilation and execution. Rejected inputs have no
runtime baseline.

| Program | C++ | C++ refs | JS |
|---|---:|---:|---:|
| escape | 45.40 ms, 7,354 bytes | 50.31 ms, 7,368 bytes | 900.71 ms, 3,559 bytes |
| dot | 43.98 ms, 7,111 bytes | 44.71 ms, 7,139 bytes | 872.66 ms, 3,707 bytes |
| dot8 | 43.82 ms, 7,109 bytes | 43.30 ms, 7,137 bytes | 895.86 ms, 3,705 bytes |

The census includes 36,041 declarations across 110 packages. Each row is the
median of three single operations. Scan loads packages and types. Analyze
performs its own load and adds dependencies. Timings overlap, so subtracting
them would give an unreliable estimate of graph cost. Score reuses a prepared
graph. Allocated bytes are cumulative, excluding subprocesses.

| Operation | ms | Bytes | Allocations |
|---|---:|---:|---:|
| Scan | 10,205.12 | 2,536,962,968 | 26,566,276 |
| Analyze | 10,466.40 | 2,608,206,744 | 27,145,961 |
| Score | 7.18 | 209,912 | 41 |
