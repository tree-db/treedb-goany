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
| id | go | 1.166 | 1.133–1.266 | 1.000× |
| id | cpp | 0.792 | 0.788–0.896 | 0.685× |
| id | rust | 0.660 | 0.656–0.728 | 0.566× |
| ptr | go | 3.748 | 3.605–4.005 | 1.000× |
| ptr | cpp | 2.947 | 2.925–3.239 | 0.793× |
| ptr | rust | 2.737 | 2.654–2.875 | 0.731× |
| both | go | 4.642 | 4.190–5.535 | 1.000× |
| both | cpp | 3.733 | 3.303–4.406 | 0.780× |
| both | rust | 3.162 | 3.051–4.973 | 0.706× |

## Program controls

Each trial processed 524,299 rows. The allocation columns cover all rows of a
separate probe with the first trial's seed. Go reports heap activity and C++
reports scalar operator new requests. JavaScript and Rust allocations were unmeasured.

| Loop | Client | Median ns | Range ns | Time / Go | Allocations | Bytes |
|---|---|---:|---:|---:|---:|---:|
| escape | go | 25.235 | 24.508–44.386 | 1.000× | 524,299 | 4,194,400 |
| escape | cpp | 56.333 | 54.472–99.591 | 2.244× | 2,097,196 | 8,913,083 |
| escape | cpp-refs | 49.883 | 46.560–75.359 | 1.914× | 1,572,897 | 6,815,887 |
| escape | js | 47.210 | 43.607–78.928 | 1.804× | — | — |
| escape | old | 90.741 | 84.201–133.337 | 3.468× | 3,145,794 | 14,684,468 |
| escape | old-refs | 78.244 | 71.844–208.815 | 2.888× | 2,621,495 | 12,587,272 |
| dot | go | 38.884 | 38.521–46.800 | 1.000× | 0 | 0 |
| dot | cpp | 81.081 | 79.495–87.968 | 2.073× | 1,048,600 | 268,441,600 |
| dot | cpp-refs | 38.737 | 37.998–43.261 | 0.986× | 2 | 512 |
| dot | js | 394.776 | 392.788–403.827 | 10.153× | — | — |
| dot | rust | 79.676 | 77.653–89.295 | 2.018× | — | — |
| dot | rust-refs | 38.095 | 37.505–41.257 | 0.974× | — | — |
| dot8 | go | 5.229 | 5.173–5.306 | 1.000× | 0 | 0 |
| dot8 | cpp | 29.164 | 27.513–35.396 | 5.531× | 1,048,600 | 33,555,200 |
| dot8 | cpp-refs | 4.295 | 4.266–4.535 | 0.820× | 2 | 64 |
| dot8 | js | 51.846 | 50.846–58.770 | 9.940× | — | — |
| dot8 | rust | 25.522 | 24.631–30.803 | 4.893× | — | — |
| dot8 | rust-refs | 14.042 | 13.963–14.232 | 2.676× | — | — |

**Byte escaping.** On the first required growth of a short byte vector,
Goany reserves at least eight bytes. This removes two growth allocations
per row on the test keys. Relative to the previous compiler, the median
paired time reduction was 35.9% (9/9 trials faster) by default
and 35.2% (9/9 trials faster) with references. The latter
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
0.986× Go. The JavaScript loop was 10.15× Go.
On eight elements, C++ with references measured 0.820× Go and JavaScript measured 9.94× Go.
The Rust generator emits two vector clones per row by default. Its reference
mode borrows both vectors and took 2.676× and 0.974× Go time on eight and 64 elements respectively.
JavaScript rounds operations to float32 and uses ordinary arrays. This comparison
does not isolate the cost of either choice.

## Tooling

Median CLI generation cost and generated source size, including selection and
output. The small bridge measures the manifest path separately.

| Roots | C++ | Rust |
|---|---:|---:|
| Page | 17.36 ms, 3,795 bytes | 16.17 ms, 1,907 bytes |
| Bridge | 15.58 ms, 371 bytes | 15.81 ms, 223 bytes |
| Bound bridge | 15.63 ms, 247 bytes | 16.48 ms, 166 bytes |

Generation in ordinary program mode includes loading the driver and helper.
These samples exclude compilation and execution. Rejected inputs have no
runtime baseline.

| Program | C++ | C++ refs | JS | Rust | Rust refs |
|---|---:|---:|---:|---:|---:|
| escape | 50.54 ms, 7,354 bytes | 50.54 ms, 7,368 bytes | 1027.70 ms, 3,559 bytes | — | — |
| dot | 60.83 ms, 7,208 bytes | 62.93 ms, 7,236 bytes | 947.67 ms, 3,799 bytes | 63.65 ms, 4,166 bytes | 51.38 ms, 4,146 bytes |
| dot8 | 48.97 ms, 7,204 bytes | 49.37 ms, 7,232 bytes | 962.53 ms, 3,795 bytes | 51.53 ms, 4,162 bytes | 51.79 ms, 4,142 bytes |

The census includes 36,041 declarations across 110 packages. Each row is the
median of three single operations. Scan loads packages and types. Analyze
performs its own load and adds dependencies. Timings overlap, so subtracting
them would give an unreliable estimate of graph cost. Score reuses a prepared
graph. Allocated bytes are cumulative, excluding subprocesses.

| Operation | ms | Bytes | Allocations |
|---|---:|---:|---:|
| Scan | 11,179.33 | 2,536,578,648 | 26,566,183 |
| Analyze | 12,048.56 | 2,609,002,512 | 27,146,108 |
| Score | 6.76 | 209,912 | 41 |
