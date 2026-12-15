# Native performance review

The C++ and Rust libraries met the 1.05× Go time target on all three page
loops. The dot controls measure two input sizes and both passing modes. Byte escaping
still needs work. These are kernel and driver results on one Linux host.
They cannot establish database throughput or latency.

[Raw samples](measurements.json) · [Reproduction](../PERFORMANCE.md) ·
[Correctness](native.md)

TreeDB `b2d155005926`, Goany `741c8d804465`,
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
| id | go | 1.192 | 1.160–1.349 | 1.000× |
| id | cpp | 0.786 | 0.776–0.798 | 0.664× |
| id | rust | 0.652 | 0.644–0.654 | 0.547× |
| ptr | go | 3.593 | 3.570–4.569 | 1.000× |
| ptr | cpp | 2.896 | 2.891–3.532 | 0.811× |
| ptr | rust | 2.652 | 2.618–3.462 | 0.735× |
| both | go | 4.383 | 4.148–5.696 | 1.000× |
| both | cpp | 3.344 | 3.260–3.768 | 0.787× |
| both | rust | 3.096 | 3.010–4.065 | 0.722× |

## Program controls

Each trial processed 524,299 rows. The allocation columns cover all rows of a
separate probe with the first trial's seed. Go reports heap activity and C++
reports scalar operator new requests. JavaScript and Rust allocations were unmeasured.

| Loop | Client | Median ns | Range ns | Time / Go | Allocations | Bytes |
|---|---|---:|---:|---:|---:|---:|
| escape | go | 26.060 | 24.395–31.214 | 1.000× | 524,299 | 4,194,400 |
| escape | cpp | 60.673 | 54.636–74.375 | 2.232× | 2,097,196 | 8,913,083 |
| escape | cpp-refs | 53.592 | 46.289–68.703 | 1.983× | 1,572,897 | 6,815,887 |
| escape | js | 45.899 | 43.552–65.637 | 1.800× | — | — |
| escape | old | 85.678 | 83.575–127.655 | 3.412× | 3,145,794 | 14,684,468 |
| escape | old-refs | 80.252 | 71.862–115.509 | 2.951× | 2,621,495 | 12,587,272 |
| dot | go | 40.969 | 38.219–46.722 | 1.000× | 0 | 0 |
| dot | cpp | 83.546 | 78.976–91.179 | 2.053× | 1,048,600 | 268,441,600 |
| dot | cpp-refs | 38.515 | 37.572–42.769 | 0.980× | 2 | 512 |
| dot | js | 400.224 | 387.419–429.724 | 10.036× | — | — |
| dot | rust | 81.741 | 76.830–98.095 | 2.047× | — | — |
| dot | rust-refs | 40.013 | 36.547–42.546 | 0.968× | — | — |
| dot | rust-refs-noslp | 40.030 | 37.123–46.154 | 0.961× | — | — |
| dot8 | go | 5.210 | 5.145–8.069 | 1.000× | 0 | 0 |
| dot8 | cpp | 28.732 | 27.027–32.436 | 5.489× | 1,048,600 | 33,555,200 |
| dot8 | cpp-refs | 4.349 | 4.265–7.033 | 0.835× | 2 | 64 |
| dot8 | js | 51.055 | 50.233–53.070 | 9.761× | — | — |
| dot8 | rust | 25.058 | 24.522–31.398 | 4.766× | — | — |
| dot8 | rust-refs | 14.002 | 13.738–14.631 | 2.677× | — | — |
| dot8 | rust-refs-noslp | 3.832 | 3.752–5.157 | 0.731× | — | — |

**Byte escaping.** On the first required growth of a short byte vector,
Goany reserves at least eight bytes. This removes two growth allocations
per row on the test keys. Relative to the previous compiler, the median
paired time reduction was 34.6% (9/9 trials faster) by default
and 35.6% (9/9 trials faster) with references. The latter
still took 1.98× Go time. The generated loop allocates
the input vector, destination vector and its grown storage. Evaluate buffer
reuse and slice ownership before expanding this path.

**Dot product.** The dot and dot8 rows use 64 and eight elements respectively.
All dot implementations come from the same Go input. The refs rows turn
on Goany's existing `-optimize-refs` option. Each row updates a different position in both vectors. See the protocol for
why the previous fixed-position Rust result was sensitive to optimization.
The default generated C++ function takes two vectors by value.
The C++ reference option makes both parameters const references and eliminates
the two per-row copies. With references the median paired ratio was
0.980× Go. The JavaScript loop was 10.04× Go.
On eight elements, C++ with references measured 0.835× Go and JavaScript measured 9.76× Go.
The Rust generator emits two vector clones per row by default. Its reference
mode borrows both vectors and took 2.677× and 0.968× Go time on eight and 64 elements respectively.
The separate no-SLP control took 0.731× and 0.961× Go time.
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
| Page | 14.97 ms, 3,795 bytes | 15.20 ms, 1,907 bytes |
| Bridge | 15.17 ms, 371 bytes | 14.68 ms, 223 bytes |
| Bound bridge | 15.05 ms, 247 bytes | 15.03 ms, 166 bytes |

Generation in ordinary program mode includes loading the driver and helper.
These samples exclude compilation and execution. Rejected inputs have no
runtime baseline.

| Program | C++ | C++ refs | JS | Rust | Rust refs |
|---|---:|---:|---:|---:|---:|
| escape | 49.33 ms, 7,354 bytes | 50.99 ms, 7,368 bytes | 936.22 ms, 3,559 bytes | — | — |
| dot | 48.85 ms, 7,208 bytes | 45.86 ms, 7,236 bytes | 889.12 ms, 3,799 bytes | 53.60 ms, 4,166 bytes | 52.15 ms, 4,146 bytes |
| dot8 | 44.05 ms, 7,204 bytes | 44.27 ms, 7,232 bytes | 984.26 ms, 3,795 bytes | 54.57 ms, 4,162 bytes | 50.14 ms, 4,142 bytes |

The census includes 36,041 declarations across 110 packages. Each row is the
median of three single operations. Scan loads packages and types. Analyze
performs its own load and adds dependencies. Timings overlap, so subtracting
them would give an unreliable estimate of graph cost. Score reuses a prepared
graph. Allocated bytes are cumulative, excluding subprocesses.

| Operation | ms | Bytes | Allocations |
|---|---:|---:|---:|
| Scan | 10,305.85 | 2,537,179,424 | 26,566,411 |
| Analyze | 10,600.06 | 2,608,589,448 | 27,145,979 |
| Score | 7.08 | 209,912 | 41 |
