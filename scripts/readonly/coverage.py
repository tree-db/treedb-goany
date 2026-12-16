"""Measure native Rust library coverage across the readonly production graph."""

import argparse
import json
import platform
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from baseline import archive, parse_pins, MANIFEST, ENGINE, COMPILER
from mvcc import ENV, call, sha256, write_json
from impact import report
import probe

# Unmerged tree-db/goany PR 22, not the released testbed compiler.
CANDIDATE = "d362c4e6f88e6096c1160558490db24fbf88c7bd"

DRIVERS = Path(__file__).resolve().with_name("page")
POINTERS = (
    "ValuePtr.Encode", "DecodeValuePtr", "EncodePackedValuePtr", "DecodePackedValuePtr",
    "IsValueLogFileID", "ValueLogFileID", "ValueLogSegmentID",
    "ValuePtrRecordLength", "ValuePtrRecordLengthHintMatches", "ValuePtrIsCompressed",
    "ValuePtrIsGrouped", "ValuePtrSubIndex", "ValuePtrMarkCompressed", "ValuePtrMarkGrouped",
    "PageChildRef", "LeafLogChildRef", "ChildRef.IsPage", "ChildRef.IsLeafLog",
    "EncodeLogRecordRef", "DecodeLogRecordRef", "LogRecordRef.ValueLogFileID",
    "LogRecordRef.RecordLength", "LogRecordRef.IsGrouped", "LogRecordRef.ValuePtr",
    "LeafLogPtrFromValuePtr",
)
HEADERS = ("PageHeader.Encode", "DecodeHeader")


def generate(tool, tree, stem):
    call(tool, "-library", "-library-records", "-backend", "rust",
         "-exports", ",".join(POINTERS + HEADERS), "-source", tree / "engine/page",
         "-output", stem, cwd=tree)
    return stem.with_suffix(".rs")


def clients(tree, tmp, name, go_source, rust_source):
    package = tree / "cmd" / name
    package.mkdir()
    shutil.copyfile(DRIVERS / go_source, package / "main.go")
    go, rust = tmp / (name + "-go"), tmp / (name + "-rust")
    call("go", "build", "-mod=readonly", "-o", go, "./cmd/" + name, cwd=tree)
    shutil.copyfile(DRIVERS / rust_source, tmp / rust_source)
    call("rustc", "--edition=2021", "-O", rust_source, "-o", rust, cwd=tmp)
    return go, rust


def differential(tree, tool, tmp):
    sys.path.insert(0, str(DRIVERS))
    from challenge import check

    module = generate(tool, tree, tmp / "generated")
    go, rust = clients(tree, tmp, "pagecheck", "reference.go.txt", "check.rs")
    control = check(go)
    if check(rust) != control:
        raise ValueError("page transcripts differ")
    return dict(control, generated=sha256(module), go=sha256(go), rust=sha256(rust),
                exports=["treedb.dev/engine/page." + x for x in POINTERS + HEADERS])


def run(args):
    if platform.system() != "Linux" or platform.machine() != "x86_64":
        raise ValueError("requires Linux amd64")
    ENV.update(GOAMD64="v1", GOEXPERIMENT="", GOPACKAGESDRIVER="off")
    output = args.output.absolute()
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    pins = parse_pins(MANIFEST.read_text())
    pins[COMPILER] = CANDIDATE
    with tempfile.TemporaryDirectory(dir=output.parent) as directory:
        tmp = Path(directory)
        tree, compiler, tool, out = tmp / "tree", tmp / "compiler", tmp / "goany", tmp / "out"
        out.mkdir()
        archive(args.engine, pins[ENGINE], tree)
        archive(args.compiler, pins[COMPILER], compiler)
        call("make", "-C", "compiler/astyle", "-f", "Makefile.cgo", cwd=compiler, cgo=True)
        call("go", "build", "-mod=readonly", "-o", tool, "./cmd", cwd=compiler, cgo=True)
        graph = json.loads(call("go", "run", "./cmd/readonly-census", tree, cwd=MANIFEST.parents[1]))
        expected = set(call("go", "list", "-deps", "./readonly", cwd=tree).decode().split())
        if expected != set(graph["Packages"]):
            raise ValueError("typed graph disagrees with go list -deps")
        write_json(out / "graph.json", graph)
        print(f"Loaded {len(expected)} packages, {len(graph['Functions'])} functions", flush=True)
        trials = out / "trials.jsonl"
        with trials.open("w") as stream:
            probe.run(graph, tree, tool, tmp, stream)
        attempts = dict(json.loads(line) for line in trials.read_text().splitlines())
        evidence = differential(tree, tool, tmp)
        data = report(graph, attempts, evidence["exports"])
        data.update(pins=pins, binary=sha256(tool), go=call("go", "version").decode().strip(),
                    rust=call("rustc", "--version").decode().strip(), differential=evidence,
                    graph_sha256=sha256(out / "graph.json"), trials_sha256=sha256(trials))
        write_json(out / "report.json", data)
        from dashboard import render
        render(out, graph, attempts, data)
        out.rename(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("engine", "compiler", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    try:
        run(parser.parse_args())
    except subprocess.CalledProcessError as error:
        if error.stderr:
            sys.stderr.buffer.write(error.stderr)
        raise
