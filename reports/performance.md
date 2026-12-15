# Native performance review

The C++ and Rust libraries met the 1.05× Go time target on all three page
loops. The dot controls measure two input sizes and both passing modes. Byte escaping
still needs work. These are kernel and driver results on one Linux host.
They cannot establish database throughput or latency.

[Raw samples](measurements.json) · [Reproduction](../PERFORMANCE.md) ·
[Correctness](native.md)

TreeDB `b2d155005926`, Goany `e3faf75999ca`,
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
| id | go | 1.182 | 1.145–1.354 | 1.000× |
| id | cpp | 0.787 | 0.784–0.815 | 0.665× |
| id | rust | 0.652 | 0.648–0.675 | 0.551× |
| ptr | go | 3.614 | 3.571–3.936 | 1.000× |
| ptr | cpp | 2.902 | 2.895–3.063 | 0.806× |
| ptr | rust | 2.643 | 2.622–2.899 | 0.730× |
| both | go | 4.247 | 4.140–5.711 | 1.000× |
| both | cpp | 3.324 | 3.266–5.385 | 0.788× |
| both | rust | 3.025 | 3.009–3.366 | 0.712× |

## Program controls

Each trial processed 524,299 rows. The allocation columns cover all rows of a
separate probe with the first trial's seed. Go reports heap activity and C++
reports scalar operator new requests. JavaScript and Rust allocations were unmeasured.

| Loop | Client | Median ns | Range ns | Time / Go | Allocations | Bytes |
|---|---|---:|---:|---:|---:|---:|
| escape | go | 24.890 | 24.455–25.733 | 1.000× | 524,299 | 4,194,400 |
| escape | cpp | 55.876 | 54.655–67.132 | 2.260× | 2,097,196 | 8,913,083 |
| escape | cpp-refs | 48.111 | 46.140–80.057 | 1.901× | 1,572,897 | 6,815,887 |
| escape | js | 45.626 | 43.846–54.519 | 1.866× | — | — |
| escape | old | 85.349 | 83.060–90.285 | 3.407× | 3,145,794 | 14,684,468 |
| escape | old-refs | 72.758 | 71.164–80.353 | 2.922× | 2,621,495 | 12,587,272 |
| dot | go | 40.663 | 38.200–42.165 | 1.000× | 0 | 0 |
| dot | cpp | 81.302 | 78.612–90.192 | 2.032× | 1,048,600 | 268,441,600 |
| dot | cpp-refs | 39.029 | 37.776–43.977 | 0.991× | 2 | 512 |
| dot | js | 393.345 | 389.215–397.131 | 9.686× | — | — |
| dot | rust | 78.307 | 77.175–91.498 | 1.926× | — | — |
| dot | rust-refs | 38.152 | 37.060–45.832 | 0.963× | — | — |
| dot | rust-refs-noslp | 40.063 | 37.247–42.997 | 0.980× | — | — |
| dot8 | go | 5.186 | 5.120–5.943 | 1.000× | 0 | 0 |
| dot8 | cpp | 29.189 | 27.082–45.531 | 5.457× | 1,048,600 | 33,555,200 |
| dot8 | cpp-refs | 4.270 | 4.215–4.308 | 0.819× | 2 | 64 |
| dot8 | js | 50.449 | 49.761–50.732 | 9.719× | — | — |
| dot8 | rust | 24.443 | 24.239–26.674 | 4.713× | — | — |
| dot8 | rust-refs | 13.999 | 13.827–14.418 | 2.699× | — | — |
| dot8 | rust-refs-noslp | 3.950 | 3.935–4.895 | 0.765× | — | — |

**Byte escaping.** On the first required growth of a short byte vector,
Goany reserves at least eight bytes. This removes two growth allocations
per row on the test keys. Relative to the previous compiler, the median
paired time reduction was 34.5% (9/9 trials faster) by default
and 35.2% (8/9 trials faster) with references. The latter
still took 1.90× Go time. The generated loop allocates
the input vector, destination vector and its grown storage. Evaluate buffer
reuse and slice ownership before expanding this path.

**Dot product.** The dot and dot8 rows use 64 and eight elements respectively.
All dot implementations come from the same Go input. The refs rows turn
on Goany's existing `-optimize-refs` option. Each row updates a different position in both vectors. See the protocol for
why the previous fixed-position Rust result was sensitive to optimization.
The default generated C++ function takes two vectors by value.
The C++ reference option makes both parameters const references and eliminates
the two per-row copies. With references the median paired ratio was
0.991× Go. The JavaScript loop was 9.69× Go.
On eight elements, C++ with references measured 0.819× Go and JavaScript measured 9.72× Go.
The Rust generator emits two vector clones per row by default. Its reference
mode borrows both vectors and took 2.699× and 0.963× Go time on eight and 64 elements respectively.
The separate no-SLP control took 0.765× and 0.980× Go time.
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
| Page | 21.54 ms, 3,795 bytes | 15.34 ms, 1,907 bytes |
| Bridge | 19.15 ms, 371 bytes | 15.87 ms, 223 bytes |
| Bound bridge | 17.40 ms, 247 bytes | 16.22 ms, 166 bytes |

Generation in ordinary program mode includes loading the driver and helper.
These samples exclude compilation and execution. Rejected inputs have no
runtime baseline.

| Program | C++ | C++ refs | JS | Rust | Rust refs |
|---|---:|---:|---:|---:|---:|
| escape | 45.00 ms, 7,354 bytes | 44.96 ms, 7,368 bytes | 872.46 ms, 3,559 bytes | — | — |
| dot | 48.14 ms, 7,208 bytes | 43.38 ms, 7,236 bytes | 867.03 ms, 3,799 bytes | 49.82 ms, 4,937 bytes | 61.43 ms, 4,917 bytes |
| dot8 | 43.77 ms, 7,204 bytes | 44.21 ms, 7,232 bytes | 944.90 ms, 3,795 bytes | 51.11 ms, 4,933 bytes | 51.19 ms, 4,913 bytes |

The census includes 36,041 declarations across 110 packages. Each row is the
median of three single operations. Scan loads packages and types. Analyze
performs its own load and adds dependencies. Timings overlap, so subtracting
them would give an unreliable estimate of graph cost. Score reuses a prepared
graph. Allocated bytes are cumulative, excluding subprocesses.

| Operation | ms | Bytes | Allocations |
|---|---:|---:|---:|
| Scan | 10,933.36 | 2,536,637,464 | 26,566,220 |
| Analyze | 10,834.30 | 2,609,053,040 | 27,146,138 |
| Score | 7.06 | 209,912 | 41 |
