# Native performance review

The C++ and Rust libraries met the 1.05× Go time target on all three page
loops. The dot controls measure two input sizes and both passing modes. Byte escaping
still needs work. These are kernel and driver results on one Linux host.
They cannot establish database throughput or latency.

[Raw samples](measurements.json) · [Reproduction](../PERFORMANCE.md) ·
[Correctness](native.md)

TreeDB `b2d155005926`, Goany `93e45b05c87e`,
previous `ae8d01f4099f`. Intel Core Ultra 5 225F, logical CPU 4.
Go 1.26.3, GCC 15.2.0, Rust 1.93.1 and Node 22.15.0. The host had background
load. The ranges show variability across nine interleaved trials. Ratios
are medians of per-seed ratios, which can differ from ratios of medians.

## Six exported functions

Each trial processed 16,777,216 inputs. The ID loop checks, sets and removes
file markers. The pointer loop encodes grouped values and decodes lengths
and sub-indices. The combined loop includes all six operations.
The [previous run](https://github.com/tree-db/treedb-goany/blob/c2a4e3f/reports/performance.md)
on an Intel i5-11400F also cleared the page target for both languages.
It used an earlier compiler revision and different toolchains. Compare
clients within each run. Differences between hosts cannot be attributed
to one change.

| Loop | Client | Median ns | Range ns | Time / Go |
|---|---|---:|---:|---:|
| id | go | 0.691 | 0.689–0.703 | 1.000× |
| id | cpp | 0.493 | 0.493–0.493 | 0.713× |
| id | rust | 0.407 | 0.406–0.407 | 0.588× |
| ptr | go | 2.386 | 2.384–2.394 | 1.000× |
| ptr | cpp | 1.555 | 1.546–1.562 | 0.652× |
| ptr | rust | 1.783 | 1.782–1.816 | 0.747× |
| both | go | 2.769 | 2.768–2.771 | 1.000× |
| both | cpp | 2.368 | 2.367–2.371 | 0.855× |
| both | rust | 1.850 | 1.849–1.862 | 0.668× |

## Program controls

Each trial processed 524,299 rows. The allocation columns cover all rows of a
separate probe with the first trial's seed. Go reports heap activity and C++
reports scalar operator new requests. JavaScript and Rust allocations were unmeasured.

| Loop | Client | Median ns | Range ns | Time / Go | Allocations | Bytes |
|---|---|---:|---:|---:|---:|---:|
| escape | go | 13.296 | 13.181–13.645 | 1.000× | 524,299 | 4,194,400 |
| escape | cpp | 30.477 | 30.323–30.848 | 2.284× | 2,097,196 | 8,913,083 |
| escape | cpp-refs | 26.090 | 25.717–26.185 | 1.964× | 1,572,897 | 6,815,887 |
| escape | js | 23.532 | 23.322–24.078 | 1.770× | — | — |
| escape | old | 39.522 | 39.330–39.751 | 2.967× | 3,145,794 | 14,684,468 |
| escape | old-refs | 34.997 | 34.617–35.307 | 2.636× | 2,621,495 | 12,587,272 |
| dot | go | 14.639 | 14.624–17.139 | 1.000× | 0 | 0 |
| dot | cpp | 26.593 | 26.578–27.016 | 1.817× | 1,048,600 | 268,441,600 |
| dot | cpp-refs | 21.428 | 21.423–21.451 | 1.464× | 0 | 0 |
| dot | js | 376.715 | 376.499–377.583 | 25.741× | — | — |
| dot | rust | 40.296 | 40.277–40.373 | 2.753× | — | — |
| dot | rust-refs | 13.839 | 13.792–13.865 | 0.945× | — | — |
| dot | rust-refs-noslp | 13.825 | 13.785–13.902 | 0.945× | — | — |
| dot8 | go | 2.859 | 2.842–2.873 | 1.000× | 0 | 0 |
| dot8 | cpp | 12.863 | 12.851–12.878 | 4.505× | 1,048,600 | 33,555,200 |
| dot8 | cpp-refs | 12.763 | 12.749–12.775 | 4.464× | 0 | 0 |
| dot8 | js | 38.278 | 38.150–38.316 | 13.388× | — | — |
| dot8 | rust | 12.999 | 12.978–16.490 | 4.551× | — | — |
| dot8 | rust-refs | 9.532 | 9.493–9.650 | 3.334× | — | — |
| dot8 | rust-refs-noslp | 1.741 | 1.716–1.751 | 0.609× | — | — |

**Byte escaping.** On the first required growth of a short byte vector,
Goany reserves at least eight bytes. This removes two growth allocations
per row on the test keys. Relative to the previous compiler, the median
paired time reduction was 22.9% (9/9 trials faster) by default
and 25.7% (9/9 trials faster) with references. The latter
still took 1.96× Go time. The generated loop allocates
the input vector, destination vector and its grown storage. Evaluate buffer
reuse and slice ownership before expanding this path.

On a Ryzen 7 9700X the [intermediate revision](https://github.com/tree-db/treedb-goany/blob/a35472b/reports/performance.md)
also avoided two allocations, but took 12.2% longer by default and 21.9%
longer with references than the earlier compiler in its paired run. That
version used a range insert for two bytes. The current version pushes
individual bytes for fixed batches of up to eight and reserves eight only
when that covers the entire append. The [Ryzen follow-up](https://github.com/tree-db/treedb-goany/blob/6223bd7/reports/performance.md)
cut paired time by 17.9% by default and 17.6% with references. Both
native libraries also met the page target on that machine. Compare
each revision against its own paired baseline.

**Dot product.** The dot and dot8 rows use 64 and eight elements respectively.
All dot implementations come from the same Go input. The refs rows turn
on Goany's existing `-optimize-refs` option. Every revisit changes the value at each rotating position in both vectors.
The test instruments the timed driver for ten traversals of each width and seed.
See the [protocol](../PERFORMANCE.md) for the earlier input patterns.
Those dot timings used a different workload.
The default generated C++ function takes two vectors by value.
The C++ reference option makes both parameters const references and eliminates
the two per-row copies. With references the median paired ratio was
1.464× Go. The JavaScript loop was 25.74× Go.
On eight elements, C++ with references measured 4.464× Go and JavaScript measured 13.39× Go.
The Rust generator emits two vector clones per row by default. Its reference
mode borrows both vectors and took 3.334× and 0.945× Go time on eight and 64 elements respectively.
The separate no-SLP control took 0.609× and 0.945× Go time.
The no-SLP row changes only rustc's instruction packing pass. The earlier
Intel run found packed multiplies in the eight-element case. Compiler
and hardware differences can affect the short loop disproportionately.
JavaScript rounds operations to float32 and uses ordinary arrays. This comparison
does not isolate the cost of either choice.

### GCC vectorization control

The C++ reference build made zero measured allocations here but was slow
on both dot loops. We recompiled the same generated C++17 and timed it
against Go with the same driver and inputs within each trial. Disabling
GCC loop vectorization removed the observed gap. Disabling only SLP
(the pass that packs independent scalar instructions) had little effect.

| GCC 15.2 option added to -O2 -ffp-contract=off | Eight elements / Go | 64 elements / Go |
|---|---:|---:|
| None | 4.484× | 1.463× |
| `-fno-tree-slp-vectorize` | 4.479× | 1.463× |
| `-fno-tree-loop-vectorize` | 0.736× | 0.948× |
| `-fno-tree-vectorize` | 0.737× | 0.948× |

This diagnostic changes compilation of the whole benchmark translation
unit, including the driver. It does not isolate one instruction or justify a
global compiler default. The [i5 run](https://github.com/tree-db/treedb-goany/blob/c2a4e3f/reports/performance.md)
with GCC 11.4 was already close to Go at 64 elements. The inputs, compiler
versions and CPUs matter. Keep both reference and default results visible.

<details><summary>Reproduction and paired samples</summary>

Use the dot and dot8 fixtures and C++ reference generation from
[program_trials](../scripts/bench.py). Compile four copies of the same
timer with the extra flags above. Keep the matching Go executable for each
length. Pin to CPU 4, process 524,299 rows, and rotate the order Go, default
GCC, no SLP, no loop vectorization, neither by one position each trial.
Use seeds 1789192 + 997 × i for i from 0 through 9, discard trial zero
and check the same sum across all five programs each time. Report the
median of paired time ratios. Raw times are nanoseconds. The labels std,
noSLP, noLoop and off correspond to the four rows in order.

```text
8 [{'std': 6690271, 'noSLP': 6701458, 'noLoop': 1105821, 'off': 1098781, 'go': 1496542}, {'noSLP': 6698593, 'noLoop': 1102468, 'off': 1097110, 'go': 1491283, 'std': 6695099}, {'noLoop': 1097322, 'off': 1096775, 'go': 1479935, 'std': 6686828, 'noSLP': 6689591}, {'off': 1102238, 'go': 1496575, 'std': 6698850, 'noSLP': 6689136, 'noLoop': 1104474}, {'go': 1493306, 'std': 6699978, 'noSLP': 6692926, 'noLoop': 1090962, 'off': 1099058}, {'std': 6689960, 'noSLP': 6696248, 'noLoop': 1097757, 'off': 1103941, 'go': 1495392}, {'noSLP': 6705151, 'noLoop': 1099355, 'off': 1101235, 'go': 1494029, 'std': 6699849}, {'noLoop': 1108102, 'off': 1103463, 'go': 1507459, 'std': 6699327, 'noSLP': 6692269}, {'off': 1102299, 'go': 1493968, 'std': 6735443, 'noSLP': 6691012, 'noLoop': 1098073}]
8 {'go': 1.0, 'std': 4.484, 'noSLP': 4.479, 'noLoop': 0.736, 'off': 0.737}
64 [{'std': 11242869, 'noSLP': 11235328, 'noLoop': 7278505, 'off': 7299747, 'go': 7678112}, {'noSLP': 11234471, 'noLoop': 7284877, 'off': 7302342, 'go': 7670625, 'std': 11234251}, {'noLoop': 7289527, 'off': 7279932, 'go': 7677984, 'std': 11233713, 'noSLP': 11235222}, {'off': 7279447, 'go': 7685015, 'std': 11238352, 'noSLP': 11240206, 'noLoop': 7279143}, {'go': 7674043, 'std': 11238376, 'noSLP': 11238074, 'noLoop': 7280063, 'off': 7276714}, {'std': 11229788, 'noSLP': 11232700, 'noLoop': 7279869, 'off': 7299598, 'go': 7677453}, {'noSLP': 11233682, 'noLoop': 7280718, 'off': 7278237, 'go': 7682943, 'std': 11235154}, {'noLoop': 7280198, 'off': 7283854, 'go': 7659181, 'std': 11234450, 'noSLP': 11236407}, {'off': 7288544, 'go': 7684993, 'std': 11233827, 'noSLP': 11234381, 'noLoop': 7280263}]
64 {'go': 1.0, 'std': 1.463, 'noSLP': 1.463, 'noLoop': 0.948, 'off': 0.948}

```

</details>

**What to prioritize.** Use these tests to catch regressions in generated
code. The eight-element Rust control is sensitive to instruction packing.
It does not establish a general optimization for the dispatched TreeDB
vector path. Prioritize [MVCC key encoding](../QUALIFICATION.md) and
test destination reuse before adding more kernels.

## Tooling

Median CLI generation cost and generated source size, including selection and
output. The small bridge measures the manifest path separately.

| Roots | C++ | Rust |
|---|---:|---:|
| Page | 8.95 ms, 3,795 bytes | 8.81 ms, 1,907 bytes |
| Bridge | 8.90 ms, 371 bytes | 9.00 ms, 223 bytes |
| Bound bridge | 8.89 ms, 247 bytes | 8.80 ms, 166 bytes |

Generation in ordinary program mode includes loading the driver and helper.
These samples exclude compilation and execution. This run used the built-in
C++ formatter. The optional rustfmt and npx tools were on PATH. Rejected inputs have no
runtime baseline.

| Program | C++ | C++ refs | JS | Rust | Rust refs |
|---|---:|---:|---:|---:|---:|
| escape | 27.13 ms, 7,566 bytes | 27.09 ms, 7,580 bytes | 25.87 ms, 3,498 bytes | — | — |
| dot | 27.51 ms, 7,429 bytes | 27.58 ms, 7,457 bytes | 26.04 ms, 3,742 bytes | 26.11 ms, 4,286 bytes | 26.43 ms, 4,266 bytes |
| dot8 | 27.69 ms, 7,424 bytes | 27.55 ms, 7,452 bytes | 26.30 ms, 3,737 bytes | 26.38 ms, 4,281 bytes | 26.37 ms, 4,261 bytes |

The census includes 36,041 declarations across 110 packages. Each row is the
median of three single operations. Scan loads packages and types. Analyze
performs its own load and adds dependencies. Timings overlap, so subtracting
them would give an unreliable estimate of graph cost. Score reuses a prepared
graph. Allocated bytes are cumulative, excluding subprocesses.

| Operation | ms | Bytes | Allocations |
|---|---:|---:|---:|
| Scan | 6,477.68 | 2,537,839,976 | 26,566,338 |
| Analyze | 6,448.70 | 2,608,855,264 | 27,145,902 |
| Score | 5.40 | 209,912 | 41 |
