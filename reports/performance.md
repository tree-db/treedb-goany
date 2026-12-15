# Native performance review

The C++ and Rust libraries met the 1.05× Go time target on all three page
loops. The dot controls measure two input sizes and both passing modes. Byte escaping
still needs work. These are kernel and driver results on one Linux host.
They cannot establish database throughput or latency.

[Raw samples](measurements.json) · [Reproduction](../PERFORMANCE.md) ·
[Correctness](native.md)

TreeDB `b2d155005926`, Goany `3e1aecea610e`,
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
| id | go | 1.201 | 1.138–1.332 | 1.000× |
| id | cpp | 0.794 | 0.788–0.910 | 0.685× |
| id | rust | 0.662 | 0.656–0.715 | 0.552× |
| ptr | go | 4.238 | 3.626–4.321 | 1.000× |
| ptr | cpp | 3.104 | 2.939–3.691 | 0.791× |
| ptr | rust | 2.761 | 2.668–3.300 | 0.729× |
| both | go | 4.321 | 4.183–6.092 | 1.000× |
| both | cpp | 3.413 | 3.298–4.761 | 0.786× |
| both | rust | 3.121 | 3.045–3.420 | 0.720× |

## Program controls

Each trial processed 524,299 rows. The allocation columns cover all rows of a
separate probe with the first trial's seed. Go reports heap activity and C++
reports scalar operator new requests. JavaScript and Rust allocations were unmeasured.

| Loop | Client | Median ns | Range ns | Time / Go | Allocations | Bytes |
|---|---|---:|---:|---:|---:|---:|
| escape | go | 24.663 | 24.143–99.326 | 1.000× | 524,299 | 4,194,400 |
| escape | cpp | 56.254 | 54.015–64.841 | 2.237× | 2,097,196 | 8,913,083 |
| escape | cpp-refs | 47.361 | 46.185–75.690 | 1.912× | 1,572,897 | 6,815,887 |
| escape | js | 43.620 | 42.442–76.302 | 1.766× | — | — |
| escape | old | 85.404 | 82.962–135.731 | 3.420× | 3,145,794 | 14,684,468 |
| escape | old-refs | 77.829 | 70.971–92.121 | 2.935× | 2,621,495 | 12,587,272 |
| dot | go | 39.632 | 38.237–55.767 | 1.000× | 0 | 0 |
| dot | cpp | 82.440 | 78.923–97.756 | 2.073× | 1,048,600 | 268,441,600 |
| dot | cpp-refs | 39.238 | 37.833–52.369 | 0.990× | 2 | 512 |
| dot | js | 398.590 | 391.395–412.982 | 10.118× | — | — |
| dot | rust | 82.400 | 77.583–89.845 | 2.008× | — | — |
| dot | rust-refs | 39.247 | 37.360–46.384 | 0.965× | — | — |
| dot | rust-refs-noslp | 38.862 | 37.392–42.083 | 0.986× | — | — |
| dot8 | go | 5.725 | 5.132–6.233 | 1.000× | 0 | 0 |
| dot8 | cpp | 33.201 | 26.989–36.874 | 5.745× | 1,048,600 | 33,555,200 |
| dot8 | cpp-refs | 4.992 | 4.584–5.813 | 0.865× | 2 | 64 |
| dot8 | js | 55.528 | 50.654–58.353 | 9.645× | — | — |
| dot8 | rust | 29.269 | 24.517–39.582 | 5.152× | — | — |
| dot8 | rust-refs | 14.290 | 13.838–15.226 | 2.526× | — | — |
| dot8 | rust-refs-noslp | 4.125 | 3.839–4.914 | 0.724× | — | — |

**Byte escaping.** On the first required growth of a short byte vector,
Goany reserves at least eight bytes. This removes two growth allocations
per row on the test keys. Relative to the previous compiler, the median
paired time reduction was 35.2% (9/9 trials faster) by default
and 35.1% (9/9 trials faster) with references. The latter
still took 1.91× Go time. The generated loop allocates
the input vector, destination vector and its grown storage. Evaluate buffer
reuse and slice ownership before expanding this path.

**Dot product.** The dot and dot8 rows use 64 and eight elements respectively.
All dot implementations come from the same Go input. The refs rows turn
on Goany's existing `-optimize-refs` option. Each row updates a different position in both vectors. See the protocol for
why the previous fixed-position Rust result was sensitive to optimization.
The default generated C++ function takes two vectors by value.
The C++ reference option makes both parameters const references and eliminates
the two per-row copies. With references the median paired ratio was
0.990× Go. The JavaScript loop was 10.12× Go.
On eight elements, C++ with references measured 0.865× Go and JavaScript measured 9.65× Go.
The Rust generator emits two vector clones per row by default. Its reference
mode borrows both vectors and took 2.526× and 0.965× Go time on eight and 64 elements respectively.
The separate no-SLP control took 0.724× and 0.986× Go time.
On this host, optimized Rust at length eight read pairs of floats and used
packed multiplies after the two scalar writes. Disabling SLP yielded scalar
multiplies. This isolates the build setting, without establishing which
instruction or hardware effect accounts for the difference.
JavaScript rounds operations to float32 and uses ordinary arrays. This comparison
does not isolate the cost of either choice.

## Tooling

Median CLI generation cost and generated source size, including selection and
output. The small bridge measures the manifest path separately.

| Roots | C++ | Rust |
|---|---:|---:|
| Page | 15.38 ms, 3,795 bytes | 15.46 ms, 1,907 bytes |
| Bridge | 15.02 ms, 371 bytes | 15.30 ms, 223 bytes |
| Bound bridge | 15.12 ms, 247 bytes | 15.57 ms, 166 bytes |

Generation in ordinary program mode includes loading the driver and helper.
These samples exclude compilation and execution. Rejected inputs have no
runtime baseline.

| Program | C++ | C++ refs | JS | Rust | Rust refs |
|---|---:|---:|---:|---:|---:|
| escape | 44.00 ms, 7,354 bytes | 47.38 ms, 7,368 bytes | 906.68 ms, 3,559 bytes | — | — |
| dot | 43.79 ms, 7,208 bytes | 43.90 ms, 7,236 bytes | 931.10 ms, 3,799 bytes | 52.77 ms, 4,166 bytes | 51.29 ms, 4,146 bytes |
| dot8 | 44.35 ms, 7,204 bytes | 44.91 ms, 7,232 bytes | 935.39 ms, 3,795 bytes | 64.27 ms, 4,162 bytes | 63.84 ms, 4,142 bytes |

The census includes 36,041 declarations across 110 packages. Each row is the
median of three single operations. Scan loads packages and types. Analyze
performs its own load and adds dependencies. Timings overlap, so subtracting
them would give an unreliable estimate of graph cost. Score reuses a prepared
graph. Allocated bytes are cumulative, excluding subprocesses.

| Operation | ms | Bytes | Allocations |
|---|---:|---:|---:|
| Scan | 12,809.26 | 2,535,558,200 | 26,566,439 |
| Analyze | 11,017.08 | 2,609,465,168 | 27,146,162 |
| Score | 7.04 | 209,912 | 41 |
