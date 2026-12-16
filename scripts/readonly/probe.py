"""Run real Goany CLI selections and rustc independently per public root."""
import json
import subprocess

from mvcc import ENV, sha256


def invoke(cmd, cwd, artifact):
    artifact.unlink(missing_ok=True)
    result = subprocess.run(cmd, cwd=cwd, capture_output=True, timeout=120,
                            env=ENV | {"CGO_ENABLED": "0", "GOAMD64": "v1"})
    diagnostic = (result.stderr + result.stdout).decode(errors="replace").strip()
    if result.returncode:
        fatal = ("panic:", "load selected package:", "ill-typed package", "no space left",
                 "internal compiler error", "cannot find crate", "permission denied")
        if result.returncode < 0 or not diagnostic or any(x in diagnostic.lower() for x in fatal):
            raise RuntimeError(f"broken probe {cmd}: {result.returncode} {diagnostic[:500]}")
        return {"status": "failed", "error": diagnostic.replace(str(cwd), ".")[:1200]}
    if not artifact.is_file() or not artifact.stat().st_size:
        raise ValueError(f"missing output from {cmd}")
    return {"status": "passed", "sha256": sha256(artifact)}


def probe(tree, tool, work, package, names, mode):
    flags = [] if mode == "scalar" else ["-library-" + mode]
    source = tree / package.removeprefix("treedb.dev/")
    stem = work / "selection"
    rust = stem.with_suffix(".rs")
    library = work / "libpage.rlib"
    emission = invoke([tool, "-library", *flags, "-source", source, "-exports", names,
                       "-backend", "rust", "-output", stem], tree, rust)
    trial = {"mode": mode, "emit": emission}
    if emission["status"] == "passed":
        trial["compile"] = invoke(["rustc", "--edition=2021", "-O", "--crate-type", "lib",
                                   "--crate-name", "page", "--remap-path-prefix", f"{work}=.", rust, "-o", library], work, library)
    return trial


def run(graph, tree, tool, work, stream):
    for key, f in graph["Functions"].items():
        pkg = graph["Packages"][f["Package"]]
        if pkg["Group"] != "engine" or not f["Export"]:
            continue
        modes = ["records"]
        if "." not in f["Export"]:
            modes.append("bytes")
            if not pkg["Imports"]:
                modes.append("scalar")
        trials = [probe(tree, tool, work, f["Package"], f["Export"], m) for m in modes]
        print(json.dumps([key, trials]), file=stream, flush=True)
