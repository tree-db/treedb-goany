# Native performance review

The C++ and Rust libraries met the 1.05× Go time target on all three page
loops. The dot controls measure two input sizes and both passing modes. Byte escaping
still needs work. These are kernel and driver results on one Linux host.
They cannot establish database throughput or latency.

[Raw samples](measurements.json) · [Reproduction](../PERFORMANCE.md) ·
[Correctness](native.md)

TreeDB `b2d155005926`, Goany `6ff2a5e889da`,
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
| id | go | 1.423 | 1.181–1.634 | 1.000× |
| id | cpp | 0.881 | 0.787–0.924 | 0.635× |
| id | rust | 0.711 | 0.648–0.838 | 0.513× |
| ptr | go | 3.855 | 3.601–4.169 | 1.000× |
| ptr | cpp | 3.172 | 2.918–3.934 | 0.871× |
| ptr | rust | 2.820 | 2.639–3.317 | 0.734× |
| both | go | 4.870 | 4.177–5.298 | 1.000× |
| both | cpp | 3.672 | 3.297–4.693 | 0.789× |
| both | rust | 3.316 | 3.033–3.711 | 0.718× |

## Program controls

Each trial processed 524,299 rows. The allocation columns cover all rows of a
separate probe with the first trial's seed. Go reports heap activity and C++
reports scalar operator new requests. JavaScript and Rust allocations were unmeasured.

| Loop | Client | Median ns | Range ns | Time / Go | Allocations | Bytes |
|---|---|---:|---:|---:|---:|---:|
| escape | go | 31.071 | 24.764–40.788 | 1.000× | 524,299 | 4,194,400 |
| escape | cpp | 64.478 | 55.324–89.171 | 2.186× | 2,097,196 | 8,913,083 |
| escape | cpp-refs | 52.270 | 47.042–74.019 | 1.733× | 1,572,897 | 6,815,887 |
| escape | js | 65.458 | 44.789–73.131 | 1.823× | — | — |
| escape | old | 103.002 | 85.305–133.392 | 3.244× | 3,145,794 | 14,684,468 |
| escape | old-refs | 82.965 | 72.209–114.875 | 2.816× | 2,621,495 | 12,587,272 |
| dot | go | 41.164 | 38.216–47.718 | 1.000× | 0 | 0 |
| dot | cpp | 80.706 | 78.713–84.636 | 2.056× | 1,048,600 | 268,441,600 |
| dot | cpp-refs | 38.396 | 37.749–51.569 | 0.972× | 2 | 512 |
| dot | js | 394.080 | 389.673–404.198 | 9.779× | — | — |
| dot | rust | 82.472 | 77.144–90.325 | 2.056× | — | — |
| dot | rust-refs | 37.673 | 37.164–40.795 | 0.986× | — | — |
| dot | rust-refs-noslp | 38.043 | 37.183–45.214 | 0.978× | — | — |
| dot8 | go | 5.629 | 5.215–5.917 | 1.000× | 0 | 0 |
| dot8 | cpp | 31.842 | 27.718–37.535 | 5.672× | 1,048,600 | 33,555,200 |
| dot8 | cpp-refs | 4.602 | 4.237–5.971 | 0.824× | 2 | 64 |
| dot8 | js | 53.085 | 51.607–54.511 | 9.496× | — | — |
| dot8 | rust | 26.269 | 24.792–33.362 | 4.812× | — | — |
| dot8 | rust-refs | 14.341 | 13.859–14.743 | 2.580× | — | — |
| dot8 | rust-refs-noslp | 3.993 | 3.845–4.510 | 0.737× | — | — |

**Byte escaping.** On the first required growth of a short byte vector,
Goany reserves at least eight bytes. This removes two growth allocations
per row on the test keys. Relative to the previous compiler, the median
paired time reduction was 37.4% (9/9 trials faster) by default
and 36.0% (9/9 trials faster) with references. The latter
still took 1.73× Go time. The generated loop allocates
the input vector, destination vector and its grown storage. Evaluate buffer
reuse and slice ownership before expanding this path.

**Dot product.** The dot and dot8 rows use 64 and eight elements respectively.
All dot implementations come from the same Go input. The refs rows turn
on Goany's existing `-optimize-refs` option. Each row updates a different position in both vectors. See the protocol for
why the previous fixed-position Rust result was sensitive to optimization.
The default generated C++ function takes two vectors by value.
The C++ reference option makes both parameters const references and eliminates
the two per-row copies. With references the median paired ratio was
0.972× Go. The JavaScript loop was 9.78× Go.
On eight elements, C++ with references measured 0.824× Go and JavaScript measured 9.50× Go.
The Rust generator emits two vector clones per row by default. Its reference
mode borrows both vectors and took 2.580× and 0.986× Go time on eight and 64 elements respectively.
The separate no-SLP control took 0.737× and 0.978× Go time.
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
| Page | 15.19 ms, 3,795 bytes | 14.71 ms, 1,907 bytes |
| Bridge | 16.64 ms, 371 bytes | 14.61 ms, 223 bytes |
| Bound bridge | 14.62 ms, 247 bytes | 15.02 ms, 166 bytes |

Generation in ordinary program mode includes loading the driver and helper.
These samples exclude compilation and execution. Rejected inputs have no
runtime baseline.

| Program | C++ | C++ refs | JS | Rust | Rust refs |
|---|---:|---:|---:|---:|---:|
| escape | 53.66 ms, 7,354 bytes | 52.66 ms, 7,368 bytes | 1010.85 ms, 3,559 bytes | — | — |
| dot | 54.09 ms, 7,208 bytes | 54.50 ms, 7,236 bytes | 1311.45 ms, 3,799 bytes | 56.52 ms, 4,166 bytes | 57.48 ms, 4,146 bytes |
| dot8 | 45.48 ms, 7,204 bytes | 48.44 ms, 7,232 bytes | 926.28 ms, 3,795 bytes | 51.59 ms, 4,162 bytes | 51.68 ms, 4,142 bytes |

The census includes 36,041 declarations across 110 packages. Each row is the
median of three single operations. Scan loads packages and types. Analyze
performs its own load and adds dependencies. Timings overlap, so subtracting
them would give an unreliable estimate of graph cost. Score reuses a prepared
graph. Allocated bytes are cumulative, excluding subprocesses.

| Operation | ms | Bytes | Allocations |
|---|---:|---:|---:|
| Scan | 13,852.64 | 2,536,504,728 | 26,566,374 |
| Analyze | 15,117.45 | 2,609,130,152 | 27,146,120 |
| Score | 7.50 | 209,912 | 41 |
