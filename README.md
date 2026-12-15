# TreeDB Goany testbed

This repository measures what selected TreeDB functions require from Goany and
provides a place to qualify generated libraries against native Go. The engine
and compiler inputs are recorded as full Git commits in
[manifests/revisions.txt](manifests/revisions.txt). The compiler pin identifies
the baseline used to assess existing restrictions.

Input preparation reads a pinned Git commit from a clean source checkout and
extracts it into a temporary directory. The checkout stays at its existing HEAD.
The fixture rejects dirty worktrees and checks for changes to HEAD or worktree
status again after use, including on failure. It removes the temporary directory
on completion. The small native Go fixture in
[internal/reference](internal/reference) provides a deterministic arithmetic
reference for bringing up the testbed.

Run the tests from the repository root with Go 1.26.0 on Linux.

```sh
go vet ./...
go test ./...
```
