# Readonly language coverage

This dashboard answers three questions. Which Go features occur in the production build? What can Goany actually emit and compile into a native Rust library? Which gaps are shared across calls from the public reader?

## Reproduce

Use Linux amd64 with Go 1.26.3, Rust 1.92 or newer, Python 3.10+, Git, make and a C++ toolchain for Goany's formatter. Both repositories may be bare. The compiler input is the candidate from [Goany PR 22](https://github.com/tree-db/goany/pull/22). The reader manifest stays unchanged. Run from the testbed root.

```sh
git init --bare /tmp/census-tree.git
git -C /tmp/census-tree.git fetch --depth=1 https://github.com/tree-db/treedb.git b31ad87feee15486df440552b6cf60a43eb956c3
git init --bare /tmp/census-compiler.git
git -C /tmp/census-compiler.git fetch --depth=1 https://github.com/tree-db/goany.git d362c4e6f88e6096c1160558490db24fbf88c7bd
python3 -B scripts/readonly/coverage.py --engine /tmp/census-tree.git \
  --compiler /tmp/census-compiler.git --output /tmp/readonly-coverage
```

Open the resulting `index.html` locally. Select a scope, search for a declaration or feature, and expand a row for the source location, static callees, feature lines, diagnostics and hashes. Select several gaps and click **Show candidates** to see which chains require that combination. Scope changes update the counters. Search and evidence filters narrow the table. The ranking always covers TreeDB.

The output directory must be new. It contains the offline dashboard, `summary.md`, the typed inventory in `graph.json`, individual selections in `trials.jsonl`, and outcomes, exact inputs, hashes and compound groups in `report.json`. Outputs are published together after all checks. Compare stable function IDs and stage outcomes across runs. Toolchain and path differences can affect binary hashes.

## Denominators

* **Analyzed** includes every named function and method declaration in packages loaded by `./readonly` for Linux amd64 v1 with CGO disabled. The package set must equal `go list -deps`. Test files, other build targets and package-level initializer expressions are outside this count. Function literals contribute to their enclosing declaration. Methods retain their receiver. Generic uses link to the original declaration.
* **Reachable** follows direct TreeDB calls from exported readonly functions and methods. A closure body may be counted even when it never executes. Interface calls and function variables have unresolved targets. External implementations remain in the inventory and form boundaries for the TreeDB ranking. This is a static graph, with no claim of runtime frequency or exhaustive dynamic reachability.
* **Probed** covers each public TreeDB function and each exported method on a public receiver as a standalone root in its real package. The runner tries records, byte mode for free functions and scalar mode for free functions in import-free packages. Other declarations remain unprobed as roots even when emitted inside a selection.
* **Emitted** requires fresh nonempty Rust source from a successful Goany invocation. **Compiled** requires rustc to produce a fresh library from that source. A successful mode counts once. A failed emission leaves compilation unknown.
* **Differential** requires separate Go and generated Rust executables over a joint selection of the named page exports. Both must match the independent wire oracle for every input. The check covers values, fields, flags, short buffers, guards, panic precedence and conversion errors. The joint artifact has its own hash. Individual compilation alone earns no differential credit. A parity mismatch aborts publication.

## Reading the estimates

The ranking models the record backend at the pinned revision. The first diagnostic is measured for each failed record selection. It can come from a type or helper encountered before the function body. The byte backend can stop even earlier at package imports. Raw diagnostics are retained per attempt.

The static model combines a subset of known record restrictions with the observed rejections. It walks nested receiver, argument and result shapes, then unions distinct gaps along every in-module direct call, including cycles. Successful compiled roots terminate that walk. A chain is counted once per starting declaration, regardless of path count. A sole gap occurs when this union contains exactly one feature. The rank puts language gaps before boundaries, then sorts by sole reachable starts, sole starts across the module and reachable chains affected. The last column counts public API roots affected anywhere in their chains.

These are estimates. A missing rule, result aliasing, implicit initialization, a compiler defect or an unresolved call can hide additional work. Conservative rules can overcount portable dependencies, constant expressions or calls that another backend handles. Absence of modeled gaps gives no compilation credit. Boundary rows include multiple distinct host services and cannot be interpreted as single compiler patches. Overlapping counts cannot be summed. Only rerunning the actual compiler measures a gain.

## Snapshot interpretation

See the [generated scorecard](COVERAGE-SNAPSHOT.md) for the complete ranking. In this run the compiler attempted 552 record selections and 127 additional byte selections. No eligible free function was in an import-free package. All 127 byte attempts failed. The import graph includes 11,910 declarations. Keep the 1,157 TreeDB declarations and the 552 attempted export roots separate when calculating rates.

The most frequent record diagnostics were slice representation (119), pointer representation (98), foreign named types (97), generics (85) and error representation (80). Broad diagnostic classes can have zero chain counts when the typed analysis assigned more specific field, argument or result gaps. The first error alone cannot tell how close an entry point is to working.

* Passing slices to helpers and supporting loops each leave three reachable starts with only that modeled gap. Examples include `node.leafValuePtrSizeFromData` and `tree.commonPrefixLen`.
* Modeling foreign named types, slice fields and slice forwarding together covers 41 starting declarations. Of those, 29 need more than one feature, 27 are reachable and 11 are probed exports. For example, the `Node` result in `node.NewNodeView` exposes a slice field even though the function body can pass a byte slice to a helper independently.
* No public readonly entry point has a single modeled blocker. The smallest set belongs to `ParseSegmentFileID` with five gaps. Do not read 33 compiled exports as a working reader.

The differential suite exercised 27 of the 33 compiled roots on 66,815 inputs. Its transcript SHA256 was `54de5bc35bae0c40adb111d1d2894454f5967afcf92fbd53f0a9274a2e47c6bc`. The remaining six have unknown parity. This page fixture is independent of the separate MVCC trial, which is outside the native readonly graph.
