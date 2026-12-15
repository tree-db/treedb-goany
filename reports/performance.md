# Native performance review

The C++ and Rust libraries met the 1.05× Go time target on all three page
loops. The dot controls measure two input sizes and both passing modes. Byte escaping
still needs work. These are kernel and driver results on one Linux host.
They cannot establish database throughput or latency.

[Raw samples](measurements.json) · [Reproduction](../PERFORMANCE.md) ·
[Correctness](native.md)

TreeDB `b2d155005926`, Goany `b8371d008d42`,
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
| id | go | 2.059 | 1.145–2.556 | 1.000× |
| id | cpp | 0.886 | 0.790–1.541 | 0.681× |
| id | rust | 0.666 | 0.654–1.099 | 0.529× |
| ptr | go | 4.051 | 3.673–4.811 | 1.000× |
| ptr | cpp | 3.139 | 3.044–3.752 | 0.774× |
| ptr | rust | 2.881 | 2.693–3.280 | 0.701× |
| both | go | 4.554 | 4.196–5.379 | 1.000× |
| both | cpp | 3.735 | 3.365–3.976 | 0.777× |
| both | rust | 3.403 | 3.118–4.230 | 0.766× |

## Program controls

Each trial processed 524,299 rows. The allocation columns cover all rows of a
separate probe with the first trial's seed. Go reports heap activity and C++
reports scalar operator new requests. JavaScript and Rust allocations were unmeasured.

| Loop | Client | Median ns | Range ns | Time / Go | Allocations | Bytes |
|---|---|---:|---:|---:|---:|---:|
| escape | go | 24.509 | 24.323–27.013 | 1.000× | 524,299 | 4,194,400 |
| escape | cpp | 54.721 | 53.990–56.488 | 2.208× | 2,097,196 | 8,913,083 |
| escape | cpp-refs | 46.635 | 45.667–55.493 | 1.904× | 1,572,897 | 6,815,887 |
| escape | js | 44.131 | 43.171–51.417 | 1.763× | — | — |
| escape | old | 83.531 | 82.272–90.252 | 3.412× | 3,145,794 | 14,684,468 |
| escape | old-refs | 71.624 | 70.955–72.940 | 2.921× | 2,621,495 | 12,587,272 |
| dot | go | 38.553 | 38.072–57.724 | 1.000× | 0 | 0 |
| dot | cpp | 79.596 | 77.879–91.631 | 2.056× | 1,048,600 | 268,441,600 |
| dot | cpp-refs | 38.261 | 37.907–45.101 | 0.996× | 2 | 512 |
| dot | js | 393.233 | 386.573–418.240 | 10.211× | — | — |
| dot | rust | 79.127 | 76.957–101.196 | 2.009× | — | — |
| dot | rust-refs | 38.751 | 37.191–56.282 | 0.980× | — | — |
| dot | rust-refs-noslp | 38.072 | 37.417–46.599 | 0.991× | — | — |
| dot8 | go | 5.214 | 5.177–5.870 | 1.000× | 0 | 0 |
| dot8 | cpp | 27.532 | 26.826–29.561 | 5.257× | 1,048,600 | 33,555,200 |
| dot8 | cpp-refs | 4.271 | 4.249–4.344 | 0.825× | 2 | 64 |
| dot8 | js | 50.521 | 50.401–57.287 | 9.736× | — | — |
| dot8 | rust | 24.470 | 24.210–33.206 | 4.676× | — | — |
| dot8 | rust-refs | 13.835 | 13.794–14.458 | 2.651× | — | — |
| dot8 | rust-refs-noslp | 3.932 | 3.911–3.981 | 0.753× | — | — |

**Byte escaping.** On the first required growth of a short byte vector,
Goany reserves at least eight bytes. This removes two growth allocations
per row on the test keys. Relative to the previous compiler, the median
paired time reduction was 35.1% (9/9 trials faster) by default
and 35.0% (9/9 trials faster) with references. The latter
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
0.996× Go. The JavaScript loop was 10.21× Go.
On eight elements, C++ with references measured 0.825× Go and JavaScript measured 9.74× Go.
The Rust generator emits two vector clones per row by default. Its reference
mode borrows both vectors and took 2.651× and 0.980× Go time on eight and 64 elements respectively.
The separate no-SLP control took 0.753× and 0.991× Go time.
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
| Page | 15.61 ms, 3,795 bytes | 16.10 ms, 1,907 bytes |
| Bridge | 15.65 ms, 371 bytes | 16.42 ms, 223 bytes |
| Bound bridge | 16.88 ms, 247 bytes | 15.73 ms, 166 bytes |

Generation in ordinary program mode includes loading the driver and helper.
These samples exclude compilation and execution. Rejected inputs have no
runtime baseline.

| Program | C++ | C++ refs | JS | Rust | Rust refs |
|---|---:|---:|---:|---:|---:|
| escape | 46.59 ms, 7,354 bytes | 54.35 ms, 7,368 bytes | 989.07 ms, 3,559 bytes | — | — |
| dot | 47.87 ms, 7,208 bytes | 46.41 ms, 7,236 bytes | 857.43 ms, 3,799 bytes | 50.50 ms, 4,937 bytes | 50.58 ms, 4,917 bytes |
| dot8 | 44.77 ms, 7,204 bytes | 49.68 ms, 7,232 bytes | 916.09 ms, 3,795 bytes | 57.33 ms, 4,933 bytes | 54.43 ms, 4,913 bytes |

The census includes 36,041 declarations across 110 packages. Each row is the
median of three single operations. Scan loads packages and types. Analyze
performs its own load and adds dependencies. Timings overlap, so subtracting
them would give an unreliable estimate of graph cost. Score reuses a prepared
graph. Allocated bytes are cumulative, excluding subprocesses.

| Operation | ms | Bytes | Allocations |
|---|---:|---:|---:|
| Scan | 11,530.38 | 2,536,314,160 | 26,566,411 |
| Analyze | 12,652.60 | 2,609,576,704 | 27,146,086 |
| Score | 6.84 | 209,912 | 41 |
