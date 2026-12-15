"""Compare independently compiled native clients with the pinned Go implementation."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time

HERE = Path(__file__).resolve().parent
CLIENTS = HERE / "clients"
EXPORTS = ("ValueLogFileID,IsValueLogFileID,ValueLogSegmentID,"
           "ValuePtrMarkGrouped,ValuePtrRecordLength,ValuePtrSubIndex")


def run(cwd, *cmd, data=b"", cgo=False):
    env = {k:v for k,v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_ATTR_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_CONFIG_NOSYSTEM="1", CGO_ENABLED="1" if cgo else "0", GOWORK="off",
               GIT_OPTIONAL_LOCKS="0", GIT_NO_REPLACE_OBJECTS="1")
    result = subprocess.run(cmd, input=data, stdout=subprocess.PIPE,
                            cwd=cwd, env=env, timeout=300)
    if result.returncode:
        raise RuntimeError(f"{cmd} failed ({result.returncode})\n"
                           + result.stdout.decode(errors="replace")[-2000:])
    return result.stdout


def verify(label, expected, actual):
    if not expected or expected != actual:
        a, b = expected.splitlines(keepends=True), actual.splitlines(keepends=True)
        i = next((i for i in range(min(len(a), len(b))) if a[i] != b[i]),
                 min(len(a), len(b)))
        raise ValueError(f"{label} mismatch on line {i+1}, "
                         f"expected {a[i:i+1]!r}, got {b[i:i+1]!r}")


def snapshot(work, name, sha):
    repo = work / ("git-" + name)
    target = work / name
    repo.mkdir()
    run(repo, "git", "init", "-q")
    remote = os.getenv(name.upper() + "_SRC", f"https://github.com/tree-db/{name}.git")
    run(repo, "git", "fetch", "-q", "--no-tags", "--depth=1", remote, sha)
    verify(name, (sha + "\n").encode(), run(repo, "git", "rev-parse", "FETCH_HEAD^{commit}"))
    target.mkdir()
    run(target, "tar", "-xf", "-", data=run(repo, "git", "-c", "core.attributesFile=" + os.devnull, "archive", sha))
    print(name, sha, flush=True)
    return target


def inputs():
    ids = [0, 1, 0x7fffffff, 0x80000000, 0xffffffff, *range(2, 253)]
    lines = [str(n) for n in ids]
    lines += [f"{size} {sub}" for sub in range(256) for size in (0, 1, 65535, 8388607)]
    return ("\n".join(lines) + "\n").encode()


def module(path):
    path.mkdir()
    (path / "go.mod").write_text("module fixture.local/test\n\ngo 1.24.0\n")


def compare_run(cwd, label, cmd, vectors, expected, data=b""):
    start = time.monotonic()
    actual = run(cwd, *cmd, data=data)
    elapsed = time.monotonic() - start
    verify(label, expected, actual)
    print(f"{label} PASS {vectors} vectors, {vectors/elapsed:.0f} vectors/s "
          f"including process and I/O, sha256 {hashlib.sha256(actual).hexdigest()}")


def libraries(work, tree, tool):
    src = tree / "engine/page"
    stage = work / "selected"
    module(stage)
    for name in ("value_log.go", "value_ptr_flags.go"):
        shutil.copyfile(src / name, stage / name)
    (decl,) = re.findall(rb"(?m)^type ValuePtr struct \{[^}]+\}", (src / "page.go").read_bytes())
    (stage / "ptr.go").write_bytes(b"package page\n" + decl + b"\n")
    oracle = work / "oracle.go"
    shutil.copyfile(CLIENTS / "oracle.go.txt", oracle)
    run(tree, "go", "build", "-mod=readonly", "-o", work / "oracle", oracle)
    data = inputs()
    expected = run(work, "./oracle", data=data)
    if len(expected.splitlines()) != 1280:
        raise ValueError("incomplete oracle output")
    for backend, ext in [("cpp", "hpp"), ("rust", "rs")]:
        for stem in ("page", "repeat"):
            run(work, tool, "-source", stage, "-library", "-exports", EXPORTS,
                "-backend", backend, "-output", work / stem)
        verify(backend + " determinism", (work / f"page.{ext}").read_bytes(),
               (work / f"repeat.{ext}").read_bytes())
    run(work, "g++", "-std=c++17", "-O2", "-I.", CLIENTS / "client.cpp", "-o", "cpp")
    run(work, "rustc", "--edition=2021", "-O", "--crate-type", "lib", "page.rs")
    run(work, "rustc", "--edition=2021", "-O", "--extern", "page=libpage.rlib",
        CLIENTS / "client.rs", "-o", "rust")
    for client in ("oracle", "cpp", "rust"):
        compare_run(work, client, ["./" + client], 1280, expected, data)


PROGRAMS = {
    "escape": (256, ("cpp", "js"), """
for i:=0;i<256;i++ {
 key:=[]byte{0,byte(i),255,0}
 buf:=appendEscaped([]byte{42},key)
 fmt.Println(len(buf))
 for j:=0;j<len(buf);j++ { fmt.Println(int(buf[j])) }
}"""),
    "dot": (257, ("cpp", "js", "rust"), """
for n:=0;n<129;n++ {
 a:=make([]float32,n)
 b:=make([]float32,n)
 for i:=0;i<len(a);i++ { a[i]=float32(i%23-11) }
 for j:=0;j<len(b);j++ { b[j]=float32(j%11-7) }
 fmt.Println(len(a))
 fmt.Println(len(b))
 fmt.Println(int(vectorops.DotFloat32Scalar(a,b)))
 if n!=64 {
  unequal:=make([]float32,128-n)
  for j:=0;j<len(unequal);j++ { unequal[j]=float32(j%11-7) }
  fmt.Println(len(a))
  fmt.Println(len(unequal))
  fmt.Println(int(vectorops.DotFloat32Scalar(a,unequal)))
 }
}"""),
    "precision": (1, ("js",), """
a:=[]float32{16777216,1,-16777216}
b:=[]float32{1,1,1}
fmt.Println(int(vectorops.DotFloat32Scalar(a,b)))"""),
}


def verify_dot_lengths(output):
    rows = output.splitlines()
    lengths = set(zip(map(int, rows[::3]), map(int, rows[1::3])))
    required = {(n, n) for n in range(129)} | {(n, 128-n) for n in range(129)}
    if lengths != required or len(rows) != 3 * len(required):
        raise ValueError("dot oracle must cover all equal and unequal length pairs")


def controls(work, tree, tool, fork, measure=False):
    for name, (count, backends, body) in PROGRAMS.items():
        src = work / name
        module(src)
        imports = '"fmt"'
        if name == "escape":
            codec = (tree / "internal/mvcckey/codec.go").read_text()
            helper = codec[codec.index("func appendEscaped("):codec.index("func grow(")]
            (src / "escape.go").write_text("package main\n" + helper)
        else:
            imports += '; "fixture.local/test/vectorops"'
            (src / "vectorops").mkdir()
            shutil.copyfile(tree / "internal/vectorops/dot_scalar.go", src / "vectorops/dot_scalar.go")
        (src / "main.go").write_text("package main\nimport (" + imports +
                                     ")\nfunc main(){\n" + body + "\n}\n")
        expected = run(src, "go", "run", ".")
        if name == "dot":
            verify_dot_lengths(expected)
        if name == "precision":
            verify("cancellation oracle", b"0\n", expected)
        labels = list(backends)
        if measure and "cpp" in labels:
            labels.append("cpp-refs")
        if measure and "rust" in labels:
            labels.append("rust-refs")
        for label in labels:
            backend = label.split("-")[0]
            flags = ["-optimize-refs"] if label.endswith("-refs") else []
            out = work / (name + "-" + label)
            out.mkdir()
            run(out, tool, "-source", src, "-backend", backend,
                "-graphics-runtime=none", "-output", out / "program", *flags)
            cmd = ["node", "program.js"]
            if backend == "cpp":
                std = "-std=c++17" if name == "dot" else "-std=c++20"
                run(out, "g++", std, "-O2", "-ffp-contract=off",
                    "-I", fork / "runtime/std/cpp", "program.cpp", "-o", "program")
                cmd = ["./program"]
            elif backend == "rust":
                run(out, "rustc", "--edition=2021", "-O", "program.rs", "-o", "program")
                cmd = ["./program"]
            compare_run(out, name + "-" + label, cmd, count, expected)


def compiler_at(work, sha):
    if not re.fullmatch("[0-9a-f]{40}", sha):
        raise ValueError("invalid native compiler commit")
    fork = snapshot(work, "goany", sha)
    tool = work / "goany-cli"
    run(fork, "make", "-C", "compiler/astyle", "-f", "Makefile.cgo", cgo=True)
    run(fork, "go", "build", "-mod=readonly", "-o", tool, "./cmd", cgo=True)
    return tool, fork


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bench", choices=("smoke", "full"))
    parser.add_argument("--measured", action="store_true",
                        help="replay the compiler used for the published measurements")
    args = parser.parse_args()
    lines = (HERE.parent / "manifests/revisions.txt").read_text().splitlines()
    pins = dict(line.split() for line in lines)
    if (len(lines) != 2 or set(pins) != {"tree-db/goany", "tree-db/treedb"}
            or not all(re.fullmatch("[0-9a-f]{40}", sha) for sha in pins.values())):
        raise ValueError("invalid revision manifest")
    manifest = "measured.txt" if args.measured else "native.txt"
    compiler = (HERE.parent / "manifests" / manifest).read_text().strip()
    if not re.fullmatch("[0-9a-f]{40}", compiler):
        raise ValueError("invalid native compiler commit")
    with tempfile.TemporaryDirectory() as scratch:
        work = Path(scratch)
        tree = snapshot(work, "treedb", pins["tree-db/treedb"])
        tool, fork = compiler_at(work, compiler)
        libraries(work, tree, tool)
        controls(work, tree, tool, fork, args.bench)
        if args.bench:
            from bench import benchmark
            revisions = dict(treedb=pins["tree-db/treedb"], goany=compiler)
            baseline = None
            if args.bench == "full":
                prior = (HERE.parent / "manifests/previous.txt").read_text().strip()
                revisions["previous"] = prior
                previous = work / "previous"
                previous.mkdir()
                baseline = compiler_at(previous, prior)
                controls(previous, tree, *baseline, measure=True)
            benchmark(run, work, tree, tool, fork, EXPORTS, args.bench == "full",
                      revisions, baseline)


if __name__ == "__main__":
    main()
