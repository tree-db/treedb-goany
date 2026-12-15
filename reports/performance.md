# Native performance review

The C++ and Rust libraries met the 1.05× Go time target on all three page
loops. The dot controls measure two input sizes and both passing modes. Byte escaping
still needs work. These are kernel and driver results on one Linux host.
They cannot establish database throughput or latency.

[Raw samples](measurements.json) · [Reproduction](../PERFORMANCE.md) ·
[Correctness](native.md)

TreeDB `b2d155005926`, Goany `9d3cf09b44c0`,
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
| id | go | 1.409 | 1.309–1.665 | 1.000× |
| id | cpp | 0.879 | 0.852–1.203 | 0.636× |
| id | rust | 0.732 | 0.694–1.194 | 0.540× |
| ptr | go | 4.114 | 3.593–5.451 | 1.000× |
| ptr | cpp | 3.767 | 3.018–4.628 | 0.978× |
| ptr | rust | 3.100 | 2.740–4.068 | 0.763× |
| both | go | 4.904 | 4.126–8.098 | 1.000× |
| both | cpp | 3.927 | 3.291–10.093 | 0.843× |
| both | rust | 3.188 | 2.999–4.834 | 0.720× |

## Program controls

Each trial processed 524,299 rows. The allocation columns cover all rows of a
separate probe with the first trial's seed. Go reports heap activity and C++
reports scalar operator new requests. JavaScript and Rust allocations were unmeasured.

| Loop | Client | Median ns | Range ns | Time / Go | Allocations | Bytes |
|---|---|---:|---:|---:|---:|---:|
| escape | go | 31.915 | 24.549–45.444 | 1.000× | 524,299 | 4,194,400 |
| escape | cpp | 56.517 | 53.933–92.350 | 2.099× | 2,097,196 | 8,913,083 |
| escape | cpp-refs | 49.254 | 46.235–70.202 | 1.543× | 1,572,897 | 6,815,887 |
| escape | js | 44.517 | 43.069–51.499 | 1.435× | — | — |
| escape | old | 91.416 | 83.184–125.740 | 3.062× | 3,145,794 | 14,684,468 |
| escape | old-refs | 79.073 | 71.579–109.875 | 2.613× | 2,621,495 | 12,587,272 |
| dot | go | 38.408 | 37.865–41.517 | 1.000× | 0 | 0 |
| dot | cpp | 79.008 | 78.098–83.807 | 2.064× | 1,048,600 | 268,441,600 |
| dot | cpp-refs | 37.723 | 37.339–42.852 | 0.984× | 2 | 512 |
| dot | js | 390.196 | 386.471–410.670 | 10.233× | — | — |
| dot | rust | 79.223 | 76.987–86.462 | 2.056× | — | — |
| dot | rust-refs | 37.659 | 37.105–42.051 | 0.978× | — | — |
| dot | rust-refs-noslp | 37.601 | 37.062–39.589 | 0.979× | — | — |
| dot8 | go | 5.332 | 5.165–6.733 | 1.000× | 0 | 0 |
| dot8 | cpp | 29.820 | 27.214–36.549 | 5.428× | 1,048,600 | 33,555,200 |
| dot8 | cpp-refs | 4.492 | 4.253–5.823 | 0.815× | 2 | 64 |
| dot8 | js | 51.895 | 50.549–59.337 | 9.664× | — | — |
| dot8 | rust | 25.155 | 24.557–33.006 | 4.681× | — | — |
| dot8 | rust-refs | 13.906 | 13.841–14.196 | 2.618× | — | — |
| dot8 | rust-refs-noslp | 3.805 | 3.755–4.694 | 0.729× | — | — |

**Byte escaping.** On the first required growth of a short byte vector,
Goany reserves at least eight bytes. This removes two growth allocations
per row on the test keys. Relative to the previous compiler, the median
paired time reduction was 35.2% (9/9 trials faster) by default
and 35.6% (9/9 trials faster) with references. The latter
still took 1.54× Go time. The generated loop allocates
the input vector, destination vector and its grown storage. Evaluate buffer
reuse and slice ownership before expanding this path.

**Dot product.** The dot and dot8 rows use 64 and eight elements respectively.
All dot implementations come from the same Go input. The refs rows turn
on Goany's existing `-optimize-refs` option. Each row updates a different position in both vectors. See the protocol for
why the previous fixed-position Rust result was sensitive to optimization.
The default generated C++ function takes two vectors by value.
The C++ reference option makes both parameters const references and eliminates
the two per-row copies. With references the median paired ratio was
0.984× Go. The JavaScript loop was 10.23× Go.
On eight elements, C++ with references measured 0.815× Go and JavaScript measured 9.66× Go.
The Rust generator emits two vector clones per row by default. Its reference
mode borrows both vectors and took 2.618× and 0.978× Go time on eight and 64 elements respectively.
The separate no-SLP control took 0.729× and 0.979× Go time.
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
| Page | 16.86 ms, 3,795 bytes | 19.11 ms, 1,907 bytes |
| Bridge | 17.03 ms, 371 bytes | 17.36 ms, 223 bytes |
| Bound bridge | 19.63 ms, 247 bytes | 21.39 ms, 166 bytes |

Generation in ordinary program mode includes loading the driver and helper.
These samples exclude compilation and execution. Rejected inputs have no
runtime baseline.

| Program | C++ | C++ refs | JS | Rust | Rust refs |
|---|---:|---:|---:|---:|---:|
| escape | 60.32 ms, 7,354 bytes | 55.00 ms, 7,368 bytes | 920.15 ms, 3,559 bytes | — | — |
| dot | 48.23 ms, 7,208 bytes | 62.69 ms, 7,236 bytes | 1062.92 ms, 3,799 bytes | 57.12 ms, 4,166 bytes | 53.31 ms, 4,146 bytes |
| dot8 | 43.95 ms, 7,204 bytes | 43.84 ms, 7,232 bytes | 901.55 ms, 3,795 bytes | 57.69 ms, 4,162 bytes | 52.82 ms, 4,142 bytes |

The census includes 36,041 declarations across 110 packages. Each row is the
median of three single operations. Scan loads packages and types. Analyze
performs its own load and adds dependencies. Timings overlap, so subtracting
them would give an unreliable estimate of graph cost. Score reuses a prepared
graph. Allocated bytes are cumulative, excluding subprocesses.

| Operation | ms | Bytes | Allocations |
|---|---:|---:|---:|
| Scan | 10,855.31 | 2,536,993,280 | 26,566,458 |
| Analyze | 10,501.72 | 2,608,018,784 | 27,146,179 |
| Score | 8.08 | 209,912 | 41 |
