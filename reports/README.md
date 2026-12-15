# Census evidence

Generate the scorecard from the root of this repository with Go 1.26.0 and a
clean TreeDB checkout containing the pinned commit.

```sh
go run ./cmd/treedb-goany scorecard -repo /path/to/clean/treedb > scorecard.json
```

The JSON records the full input revisions, selected build, denominator, direct
and transitive counts, and the hypothetical marginal effect of removing each
individual blocker class. To confirm stable output, repeat the command in a
second temporary directory and compare the JSON bytes. To measure the analysis
itself, build the CLI once and time its `scorecard` invocation after warming Go's
dependency and build caches. This new analysis has no prior runtime or
allocation baseline.
