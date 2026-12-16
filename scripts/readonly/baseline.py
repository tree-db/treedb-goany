"""Build an independent Go oracle from a pinned TreeDB Git object."""

import argparse
import base64
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
MANIFEST = HERE.parents[1] / "manifests" / "readonly.txt"
ENGINE = "tree-db/treedb"
COMPILER = "tree-db/goany"
FORBIDDEN = {"treedb.dev", "net/http", "treedb.dev/engine/kv",
             "treedb.dev/engine/db", "treedb.dev/engine/caching"} | {
    "treedb.dev/internal/" + name for name in
    "zipper freelist template rootpublication commitlog memtable skiplist dictdb templatedb".split()
}


def parse_pins(text):
    pins = {}
    for line in text.splitlines():
        repo, sha = line.split()
        if repo in pins or not re.fullmatch("[0-9a-f]{40}", sha) or not int(sha, 16):
            raise ValueError(f"invalid or duplicate revision for {repo}")
        pins[repo] = sha
    if pins.keys() != {ENGINE, COMPILER}:
        raise ValueError("expected TreeDB and Goany pins")
    return pins


def check_revision(expected, actual):
    if expected != actual:
        raise ValueError(f"expected commit {expected}, got {actual}")


def check_deps(deps):
    if "treedb.dev/readonly" not in deps or deps & FORBIDDEN:
        raise ValueError(f"invalid production graph, forbidden {sorted(deps & FORBIDDEN)}")


def validate_points(rows, mixed):
    empty = missing = external = 0
    seen = set()
    for row in rows:
        key = base64.b64decode(row["key"], validate=True)
        value = row["value"]
        if key in seen or row["found"] is not (value is not None):
            raise ValueError(f"duplicate or ambiguous presence for {key!r}")
        seen.add(key)
        if value is not None:
            base64.b64decode(value, validate=True)
        if not isinstance(row["external"], bool) or (row["external"] and not row["found"]):
            raise ValueError("pointer on absent result")
        empty += value == ""
        missing += value is None
        external += row["external"]
    if not (empty and missing and bool(external) == mixed):
        raise ValueError("fixture lacks required coverage or has unexpected pointers")
    return len(seen), empty, missing, external


def validate_store(base, mixed, measure):
    expected = json.loads((base / "expected.json").read_text())
    counts = validate_points(expected["points"], mixed)
    if counts != (2055, 255, 7, 1023 if mixed else 0):
        raise ValueError(f"unexpected point coverage {counts}")
    scans = expected["scans"]
    if [len(s["rows"]) for s in scans] != [2048, 2048, 768, 768, 0, 0, 1, 1]:
        raise ValueError("incomplete scan coverage")
    for forward, reverse in zip(scans[::2], scans[1::2]):
        if (forward["reverse"] or not reverse["reverse"]
                or forward["rows"] != reverse["rows"][::-1]):
            raise ValueError("scan order mismatch")
    root = json.loads((base / "root.json").read_text())
    if not 2 <= root["root"] < root["limit"] or not (base / "store/index.db").is_file():
        raise ValueError("invalid snapshot")
    if measure:
        trials = json.loads((base / "times.json").read_text())["trials"]
        for op, n in (("Open", 100), ("Get", 2055), ("Has", 2055)):
            if sum(t["Op"] == op and t["Calls"] == n for t in trials) != 9:
                raise ValueError(f"incomplete {op} measurements")
    print(f"{base.name}: points, empty, absent, external = {counts}")


def archive(engine, revision, dst):
    git = ["git", "--no-replace-objects", "-C", str(engine)]
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    actual = subprocess.check_output(
        git + ["rev-parse", "--verify", "--end-of-options", revision + "^{commit}"],
        env=env, text=True).strip()
    check_revision(revision, actual)
    # git archive applies export-ignore and export-subst from local attributes.
    # Read regular blobs directly, including from bare and shallow repositories.
    records = subprocess.check_output(git + ["ls-tree", "-rz", "--full-tree", revision], env=env)
    files = []
    for record in records.rstrip(b"\0").split(b"\0"):
        header, name = record.split(b"\t", 1)
        mode, kind, oid = header.split()
        path = Path(os.fsdecode(name))
        if (kind != b"blob" or mode not in (b"100644", b"100755")
                or path.is_absolute() or ".." in path.parts):
            raise ValueError(f"unsupported snapshot entry {record!r}")
        files.append((path, mode, oid))
    dst.mkdir()
    with tempfile.TemporaryFile() as stream:
        subprocess.run(git + ["cat-file", "--batch"], env=env, check=True, stdout=stream,
                       input=b"".join(oid + b"\n" for _, _, oid in files))
        stream.seek(0)
        for path, mode, oid in files:
            actual, kind, size = stream.readline().split()
            data = stream.read(int(size))
            if (actual != oid or kind != b"blob" or len(data) != int(size)
                    or stream.read(1) != b"\n"):
                raise ValueError(f"invalid blob for {path}")
            target = dst / path
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as output:
                output.write(data)
            target.chmod(int(mode, 8) & 0o777)


def run(engine, output, measure):
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    pins = parse_pins(MANIFEST.read_text())
    with tempfile.TemporaryDirectory(dir=output.parent) as work:
        tmp = Path(work).resolve()
        src, out = tmp / "src", tmp / "results"
        archive(engine, pins[ENGINE], src)
        out.mkdir()
        env = dict(os.environ, GOWORK="off", CGO_ENABLED="0", GOENV="off")
        for key in ("GOOS", "GOARCH", "GOEXPERIMENT"):
            env.pop(key, None)

        def go(*args, **target):
            return subprocess.check_output(["go", *args], cwd=src, env=env | target,
                                           text=True).strip()

        deps = {}
        for label, target in (("native", {}), ("wasm", dict(GOOS="js", GOARCH="wasm"))):
            graph = set(go("list", "-deps", "./readonly", **target).splitlines())
            check_deps(graph)
            deps[label] = sorted(graph)
        tests = set(go("list", "-deps", "-test", "./readonly").splitlines())
        deps["test_only"] = sorted(tests.difference(deps["native"]))
        metadata = dict(pins=pins, deps=deps, toolchain=go("version"),
                        flags=env.get("GOFLAGS", ""), schema=1)
        (out / "manifest.json").write_text(json.dumps(metadata, indent=2) + "\n")
        overlay = tmp / "overlay.json"
        overlay.write_text(json.dumps({"Replace": {
            str(src / "readonly" / f"goany_{name}_test.go"): str(HERE / f"{name}.go.txt")
            for name in ("selection", "oracle")
        }}))
        binary = tmp / "oracle"
        go("test", "-overlay", str(overlay), "-c", "-o", str(binary), "./readonly")
        subprocess.run([binary, "-test.run=^TestGoanyOracle$", "-test.v"], cwd=src,
                       check=True, env=env | {"ORACLE_OUT": str(out),
                                              "ORACLE_MEASURE": str(int(measure))})
        for name in ("inline", "mixed"):
            validate_store(out / name, name == "mixed", measure)
        out.rename(output)
        print({k: len(v) for k, v in deps.items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", type=Path, required=True, help="local Git repo containing pin")
    parser.add_argument("--output", type=Path, required=True, help="new directory for stores and oracle")
    parser.add_argument("--measure", action="store_true", help="record native read timings")
    args = parser.parse_args()
    run(args.engine, args.output, args.measure)
