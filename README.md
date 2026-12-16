# TreeDB Goany testbed

This repository measures what selected TreeDB functions require from Goany and
provides a place to qualify generated libraries against native Go. The engine
and compiler inputs are recorded as full Git commits in
[manifests/revisions.txt](manifests/revisions.txt). The compiler pin identifies
the baseline used to assess existing restrictions.

Run `bash scripts/qualify.sh` to compare generated C++ and Rust libraries
with TreeDB in Go. [Native qualification](QUALIFICATION.md) uses a separate
[compiler revision](manifests/native.txt) with library support. Published timings identify a
[separate measured revision](manifests/measured.txt). The census screens a broader set of functions than the library backend accepts.

Input preparation reads a pinned Git commit from a clean source checkout and
extracts it into a temporary directory. The checkout stays at its existing HEAD.
The fixture rejects dirty worktrees and checks for changes to HEAD or worktree
status again after use, including on failure. It removes the temporary directory
on completion. The small native Go fixture in
[internal/reference](internal/reference) provides a deterministic arithmetic
reference for bringing up the testbed.

Run the tests from the repository root with Go 1.26.3 on Linux.

```sh
go vet ./...
go test ./...
```

## Readonly coverage

[Generate the offline Rust coverage dashboard](COVERAGE.md) or view the
[pinned feature ranking](COVERAGE-SNAPSHOT.md). This uses the readonly
production graph and individual compiler probes.

## Function census

```sh
go run ./cmd/treedb-goany census -repo /path/to/clean/treedb > census.json
```

The census loads `./...` from the pinned module with build-selected syntax and
Go types under `linux/amd64`, `GOAMD64=v1`, `CGO_ENABLED=0`, default build
tags and no workspace overrides. It reports the Go toolchain version. Use
Go 1.26.3 to reproduce the reference build selection. Load and type-check errors
fail the command before it writes JSON.

The denominator counts declared functions and methods, including `init` and
bodyless declarations. Tests, generated test mains, function literals and
dependency packages do not contribute to the denominator. Method IDs contain
the package import path, receiver name and method name. Repeated `init` and
blank declarations use a source position suffix. Locations use physical paths
relative to the archive root.

The direct screen covers fixed arrays, channel types, sends and select
statements, goroutine statements, and labeled branches and fallthrough. These
match the baseline
[Goany syntax checker](https://github.com/tree-db/goany/blob/465a93b00fe1aebee718f09a09c3aec3cf6f8e08/compiler/syntax_checker.go#L77-L129).
It also flags channel receive and range operations and bodyless declarations,
which reach the baseline
[unguarded Goany body traversal](https://github.com/tree-db/goany/blob/465a93b00fe1aebee718f09a09c3aec3cf6f8e08/compiler/base_pass.go#L818-L826).
Diagnostic positions cover the function declaration, including its signature and
nested literals. A direct-eligible function cleared these local checks.
Backend behavior requires separate execution evidence.

## Call dependencies and scorecard

```sh
go run ./cmd/treedb-goany scorecard -repo /path/to/clean/treedb
go run ./cmd/treedb-goany explain -repo /path/to/clean/treedb -function 'treedb.dev/engine/page.ValueLogFileID'
```

Use an exact function ID from `census` for `explain`. The dependency analysis
follows statically resolved Go calls within the selected module, including
private callees, concrete methods, imported module-local helpers and generic
instantiations. A bodyless declaration, a call outside this module, or an
unresolved function value or interface call counts as a native boundary.
Functions with no reachable blocker in this model count as call-graph eligible.
The explanation gives one shortest witness per class with physical call sites
and the terminating reason. Cycles inherit any reachable blocker and require
no special-case recursion depth limit.

The scorecard ranks each class by the number of distinct functions whose only
reachable blockers belong to it. Each row shows how many blocked functions and
native boundaries would remain after removing that class alone. External call
targets and their observed call sites are listed by symbol. The ranking
estimates the effect of full support for a class under the modeled conditions.
It does not measure portability or implementation effort.

The analysis includes syntactic call sites in dead branches and attributes
nested literals to their enclosing declaration. It does not perform points-to
analysis, inspect dependency bodies, propagate type-only dependencies, or
model initialization, global state, runtime effects or backend-specific
semantics. Generated libraries require native differential verification.

See [reports](reports/README.md) for the scorecard reproduction command.

## Performance

See the [measured results](reports/performance.md) and use [the performance protocol](PERFORMANCE.md) for matched Go, C++ and Rust
workloads, program controls, allocation probes and census costs.
