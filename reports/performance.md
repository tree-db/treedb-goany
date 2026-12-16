# Native performance review

The C++ and Rust libraries met the 1.05× Go time target on all three page
loops. The dot controls measure two input sizes and both passing modes. Byte escaping
still needs work. These are kernel and driver results on one Linux host.
They cannot establish database throughput or latency.

[Raw samples](measurements.json) · [Reproduction](../PERFORMANCE.md) ·
[Correctness](native.md)

TreeDB `b2d155005926`, Goany `ed2e11b4ab02`,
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
| id | go | 0.691 | 0.689–0.694 | 1.000× |
| id | cpp | 0.493 | 0.492–0.493 | 0.714× |
| id | rust | 0.407 | 0.406–0.409 | 0.589× |
| ptr | go | 2.386 | 2.385–2.394 | 1.000× |
| ptr | cpp | 1.549 | 1.543–1.577 | 0.649× |
| ptr | rust | 1.783 | 1.782–1.786 | 0.747× |
| both | go | 2.769 | 2.768–2.775 | 1.000× |
| both | cpp | 2.368 | 2.367–2.377 | 0.855× |
| both | rust | 1.850 | 1.849–1.865 | 0.668× |

## Program controls

Each trial processed 524,299 rows. The allocation columns cover all rows of a
separate probe with the first trial's seed. Go reports heap activity and C++
reports scalar operator new requests. JavaScript and Rust allocations were unmeasured.

| Loop | Client | Median ns | Range ns | Time / Go | Allocations | Bytes |
|---|---|---:|---:|---:|---:|---:|
| escape | go | 13.284 | 13.231–13.518 | 1.000× | 524,299 | 4,194,400 |
| escape | cpp | 30.548 | 30.290–30.616 | 2.285× | 2,097,196 | 8,913,083 |
| escape | cpp-refs | 25.939 | 25.643–26.443 | 1.951× | 1,572,897 | 6,815,887 |
| escape | js | 23.527 | 23.175–24.151 | 1.777× | — | — |
| escape | old | 39.492 | 39.303–39.683 | 2.965× | 3,145,794 | 14,684,468 |
| escape | old-refs | 34.848 | 34.683–35.203 | 2.634× | 2,621,495 | 12,587,272 |
| dot | go | 14.644 | 14.625–14.745 | 1.000× | 0 | 0 |
| dot | cpp | 26.594 | 26.576–26.673 | 1.817× | 1,048,600 | 268,441,600 |
| dot | cpp-refs | 21.434 | 21.429–21.459 | 1.464× | 0 | 0 |
| dot | js | 377.065 | 376.889–377.752 | 25.749× | — | — |
| dot | rust | 40.320 | 40.273–40.358 | 2.753× | — | — |
| dot | rust-refs | 13.873 | 13.770–13.951 | 0.947× | — | — |
| dot | rust-refs-noslp | 13.854 | 13.800–13.900 | 0.946× | — | — |
| dot8 | go | 2.860 | 2.853–2.881 | 1.000× | 0 | 0 |
| dot8 | cpp | 12.858 | 12.853–12.903 | 4.495× | 1,048,600 | 33,555,200 |
| dot8 | cpp-refs | 12.761 | 12.752–12.779 | 4.458× | 0 | 0 |
| dot8 | js | 38.265 | 38.136–38.334 | 13.346× | — | — |
| dot8 | rust | 13.008 | 12.991–13.176 | 4.551× | — | — |
| dot8 | rust-refs | 9.529 | 9.510–9.613 | 3.333× | — | — |
| dot8 | rust-refs-noslp | 1.742 | 1.724–1.771 | 0.607× | — | — |

**Byte escaping.** On the first required growth of a short byte vector,
Goany reserves at least eight bytes. This removes two growth allocations
per row on the test keys. Relative to the previous compiler, the median
paired time reduction was 22.8% (9/9 trials faster) by default
and 25.8% (9/9 trials faster) with references. The latter
still took 1.95× Go time. The generated loop allocates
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
1.464× Go. The JavaScript loop was 25.75× Go.
On eight elements, C++ with references measured 4.458× Go and JavaScript measured 13.35× Go.
The Rust generator emits two vector clones per row by default. Its reference
mode borrows both vectors and took 3.333× and 0.947× Go time on eight and 64 elements respectively.
The separate no-SLP control took 0.607× and 0.946× Go time.
The no-SLP row changes only rustc's instruction packing pass. The earlier
Intel run found packed multiplies in the eight-element case. Compiler
and hardware differences can affect the short loop disproportionately.
JavaScript rounds operations to float32 and uses ordinary arrays. This comparison
does not isolate the cost of either choice.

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
| Page | 8.94 ms, 3,795 bytes | 8.96 ms, 1,907 bytes |
| Bridge | 8.96 ms, 371 bytes | 8.93 ms, 223 bytes |
| Bound bridge | 8.92 ms, 247 bytes | 8.93 ms, 166 bytes |

Generation in ordinary program mode includes loading the driver and helper.
These samples exclude compilation and execution. This run used the built-in
C++ formatter. The optional rustfmt and npx tools were on PATH. Rejected inputs have no
runtime baseline.

| Program | C++ | C++ refs | JS | Rust | Rust refs |
|---|---:|---:|---:|---:|---:|
| escape | 27.16 ms, 7,566 bytes | 26.77 ms, 7,580 bytes | 25.93 ms, 3,498 bytes | — | — |
| dot | 27.75 ms, 7,429 bytes | 27.48 ms, 7,457 bytes | 26.39 ms, 3,742 bytes | 26.45 ms, 4,286 bytes | 26.54 ms, 4,266 bytes |
| dot8 | 27.56 ms, 7,424 bytes | 27.48 ms, 7,452 bytes | 26.19 ms, 3,737 bytes | 26.44 ms, 4,281 bytes | 26.47 ms, 4,261 bytes |

The census includes 36,041 declarations across 110 packages. Each row is the
median of three single operations. Scan loads packages and types. Analyze
performs its own load and adds dependencies. Timings overlap, so subtracting
them would give an unreliable estimate of graph cost. Score reuses a prepared
graph. Allocated bytes are cumulative, excluding subprocesses.

| Operation | ms | Bytes | Allocations |
|---|---:|---:|---:|
| Scan | 6,074.06 | 2,536,673,136 | 26,566,358 |
| Analyze | 6,588.58 | 2,608,717,224 | 27,145,894 |
| Score | 5.32 | 209,912 | 41 |
### GCC vectorization control

The C++ reference build made zero measured allocations here but was slow
on both dot loops. We recompiled the same generated C++17 and timed it
against Go with the same driver and inputs within each trial. Disabling
GCC loop vectorization removed the observed gap. Disabling only SLP
(the pass that packs independent scalar instructions) had little effect.

| GCC 15.2 option added to -O2 -ffp-contract=off | Eight elements / Go | 64 elements / Go |
|---|---:|---:|
| None | 4.461× | 1.463× |
| `-fno-tree-slp-vectorize` | 4.464× | 1.464× |
| `-fno-tree-loop-vectorize` | 0.735× | 0.948× |
| `-fno-tree-vectorize` | 0.735× | 0.949× |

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
8 [{'std': 6689936, 'noSLP': 6684852, 'noLoop': 1098390, 'off': 1099196, 'go': 1504864}, {'noSLP': 6705448, 'noLoop': 1103632, 'off': 1098230, 'go': 1502243, 'std': 6701469}, {'noLoop': 1108607, 'off': 1098642, 'go': 1504445, 'std': 6708350, 'noSLP': 6689840}, {'off': 1104238, 'go': 1492696, 'std': 6695800, 'noSLP': 6693496, 'noLoop': 1098278}, {'go': 1505715, 'std': 6699686, 'noSLP': 6693046, 'noLoop': 1104449, 'off': 1108342}, {'std': 6692132, 'noSLP': 6685222, 'noLoop': 1098190, 'off': 1099367, 'go': 1493177}, {'noSLP': 6699856, 'noLoop': 1100434, 'off': 1098439, 'go': 1495433, 'std': 6697306}, {'noLoop': 1104451, 'off': 1097551, 'go': 1509419, 'std': 6709239, 'noSLP': 6689484}, {'off': 1100450, 'go': 1492599, 'std': 6700557, 'noSLP': 6689185, 'noLoop': 1098846}]
8 {'go': 1.0, 'std': 4.461, 'noSLP': 4.464, 'noLoop': 0.735, 'off': 0.735}
64 [{'std': 11239679, 'noSLP': 11231604, 'noLoop': 7285285, 'off': 7286468, 'go': 7681226}, {'noSLP': 11234335, 'noLoop': 7282344, 'off': 7293713, 'go': 7674146, 'std': 11232702}, {'noLoop': 7287048, 'off': 7283535, 'go': 7667158, 'std': 11243451, 'noSLP': 11233346}, {'off': 7280717, 'go': 7689451, 'std': 11241869, 'noSLP': 11238550, 'noLoop': 7279590}, {'go': 7676793, 'std': 11233776, 'noSLP': 11232124, 'noLoop': 7276130, 'off': 7277141}, {'std': 11236333, 'noSLP': 11233442, 'noLoop': 7285687, 'off': 7352777, 'go': 7686420}, {'noSLP': 11286263, 'noLoop': 7282077, 'off': 7284585, 'go': 7684288, 'std': 11234617}, {'noLoop': 7289129, 'off': 7283532, 'go': 7671797, 'std': 11236022, 'noSLP': 11261821}, {'off': 7278488, 'go': 7674761, 'std': 11234726, 'noSLP': 11233561, 'noLoop': 7281131}]
64 {'go': 1.0, 'std': 1.463, 'noSLP': 1.464, 'noLoop': 0.948, 'off': 0.949}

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
| Page | 8.94 ms, 3,795 bytes | 8.96 ms, 1,907 bytes |
| Bridge | 8.96 ms, 371 bytes | 8.93 ms, 223 bytes |
| Bound bridge | 8.92 ms, 247 bytes | 8.93 ms, 166 bytes |

Generation in ordinary program mode includes loading the driver and helper.
These samples exclude compilation and execution. This run used the built-in
C++ formatter. The optional rustfmt and npx tools were on PATH. Rejected inputs have no
runtime baseline.

| Program | C++ | C++ refs | JS | Rust | Rust refs |
|---|---:|---:|---:|---:|---:|
| escape | 27.16 ms, 7,566 bytes | 26.77 ms, 7,580 bytes | 25.93 ms, 3,498 bytes | — | — |
| dot | 27.75 ms, 7,429 bytes | 27.48 ms, 7,457 bytes | 26.39 ms, 3,742 bytes | 26.45 ms, 4,286 bytes | 26.54 ms, 4,266 bytes |
| dot8 | 27.56 ms, 7,424 bytes | 27.48 ms, 7,452 bytes | 26.19 ms, 3,737 bytes | 26.44 ms, 4,281 bytes | 26.47 ms, 4,261 bytes |

The census includes 36,041 declarations across 110 packages. Each row is the
median of three single operations. Scan loads packages and types. Analyze
performs its own load and adds dependencies. Timings overlap, so subtracting
them would give an unreliable estimate of graph cost. Score reuses a prepared
graph. Allocated bytes are cumulative, excluding subprocesses.

| Operation | ms | Bytes | Allocations |
|---|---:|---:|---:|
| Scan | 6,074.06 | 2,536,673,136 | 26,566,358 |
| Analyze | 6,588.58 | 2,608,717,224 | 27,145,894 |
| Score | 5.32 | 209,912 | 41 |
