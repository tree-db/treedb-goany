"""Checked, paired single-thread measurements for the pinned qualification."""
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
from statistics import median
import time

HERE = Path(__file__).resolve().parent
PERF = HERE / "perf"


def checked(samples, seen):
    checksums = {pair[0] for pair in samples.values()}
    if len(checksums) != 1 or not all(a > 0 and b > 0 for a, b in samples.values()):
        raise ValueError(f"invalid measurement or divergent checksums: {samples}")
    checksum = checksums.pop()
    if checksum in seen:
        raise ValueError("checksum did not respond to seed")
    seen.add(checksum)
    return checksum


def trials(run, work, mode, cmds, rows, count):
    raw, seen = [], set()
    names = list(cmds)
    for i in range(count + 1):
        seed = (0x913db37 + i * 0x9e3779b1) & 0xffffffff
        offset = i % len(names)
        samples = {}
        for name in names[offset:] + names[:offset]:
            result = run(work, *cmds[name], data=f"{mode} {seed} {rows}\n".encode())
            checksum, ns = map(int, result.split())
            samples[name] = (checksum, ns)
        checksum = checked(samples, seen)
        if i:
            raw.append(dict(seed=seed, checksum=checksum, ns={k: v[1] for k, v in samples.items()}))
    summary = {}
    for name in names:
        costs = [s["ns"][name] / rows for s in raw]
        ratios = [s["ns"][name] / s["ns"]["go"] for s in raw]
        summary[name] = [round(x, 4) for x in (min(costs), median(costs), max(costs), median(ratios))]
    print(mode, summary, flush=True)
    return dict(rows=rows, samples=raw, summary=summary)


def generation(run, work, tool, exports, count):
    result = {}
    stage = work / "selected"
    (stage / "bench.go").write_text("package page\nfunc Bridge(x uint32) uint32 { return helper(x) }\n"
                                    "func helper(x uint32) uint32 { return x ^ 1 }\n")
    (work / "binding.json").write_text(
        '[{"go":"helper","native":"native_helper","params":["uint32"],"result":"uint32"}]')
    for backend, ext in (("cpp", "hpp"), ("rust", "rs")):
        for name, roots, flags in (("page", exports, ()), ("plain", "Bridge", ()),
                                   ("bound", "Bridge", ("-bindings", "binding.json"))):
            ns = []
            reference = None
            for _ in range(count + 1):
                start = time.perf_counter_ns()
                run(work, tool, "-source", stage, "-library", "-exports", roots,
                    "-backend", backend, "-output", work / "measured", *flags)
                elapsed = time.perf_counter_ns() - start
                data = (work / f"measured.{ext}").read_bytes()
                if not data or reference is not None and data != reference:
                    raise ValueError("unstable generation")
                if name == "page" and data != (work / f"page.{ext}").read_bytes():
                    raise ValueError("unselected declarations altered export")
                if name == "bound" and b"native_helper" not in data:
                    raise ValueError("missing binding")
                reference = data
                ns.append(elapsed)
            result[f"{backend}-{name}"] = dict(ns=ns[1:], bytes=len(data),
                                               sha256=hashlib.sha256(data).hexdigest())
    return result


def benchmark(run, work, tree, tool, fork, exports, full, pins, baseline):
    count = 9 if full else 1
    rows = 1 << (24 if full else 16)
    shutil.copyfile(PERF / "page.go.txt", work / "bench.go")
    run(tree, "go", "build", "-mod=readonly", "-o", work / "bench-go", work / "bench.go")
    run(work, "g++", "-std=c++17", "-O3", "-I.", PERF / "page.cpp", "-o", "bench-cpp")
    run(work, "rustc", "--edition=2021", "-O", "--extern", "page=libpage.rlib",
        PERF / "page.rs", "--crate-name", "caller", "-o", "bench-rust")
    cmds = {lang: ["./bench-" + lang] for lang in ("go", "cpp", "rust")}
    report = dict(pins=pins, host=platform.machine(), affinity=sorted(os.sched_getaffinity(0)),
                  versions=[run(work, *cmd.split()).decode().splitlines()[0] for cmd in
                            ("go version", "g++ --version", "rustc --version", "node --version")],
                  flags={k: os.getenv(k, "") for k in ("GOFLAGS", "GOMAXPROCS", "GOAMD64")},
                  binary_bytes={k: (work / v[0]).stat().st_size for k, v in cmds.items()})
    report["generation"] = generation(run, work, tool, exports, count)
    report["workloads"] = {mode: trials(run, work, mode, cmds, rows, count)
                           for mode in ("id", "ptr", "both")}
    for name in ("escape", "dot", "dot8"):
        report["workloads"][name] = program_trials(run, work, tool, fork, name, count, full, baseline)
    if full:
        report["census"] = run(HERE.parent, "env", f"CENSUS_ARCHIVE={tree}", "go", "test",
                               "-run=^$", "-bench=^BenchmarkPinned$", "-benchmem", "-benchtime=1x",
                               "-count=3", "./internal/census").decode().splitlines()
    print("BENCH", json.dumps(report), flush=True)


def program_trials(run, work, tool, fork, name, count, full, baseline):
    # Reuse the already verified unmodified TreeDB helpers. Only the driver changes.
    fixture = "dot" if name == "dot8" else name
    src = work / fixture
    driver = (PERF / f"{fixture}.go.txt").read_text()
    if fixture == "dot":
        driver = driver.replace("VECTOR_LENGTH", "8" if name == "dot8" else "64")
    (src / "workload.go").write_text(driver)
    shutil.copyfile(PERF / "timer.go.txt", src / "main.go")
    go = src / "reference"
    run(src, "go", "build", "-mod=readonly", "-o", go, ".")
    (src / "main.go").write_text('package main\nfunc main(){ workload(1, 1) }\n')
    cmds = {"go": [go]}
    metadata = {}
    probes = {"go": [go]}
    configs = [("cpp", "cpp", (), tool, fork),
               ("cpp-refs", "cpp", ("-optimize-refs",), tool, fork),
               ("js", "js", (), tool, fork)]
    if fixture == "dot":
        configs.extend([("rust", "rust", (), tool, fork),
                        ("rust-refs", "rust", ("-optimize-refs",), tool, fork)])
    if baseline and name == "escape":
        configs.extend([("old", "cpp", (), *baseline),
                        ("old-refs", "cpp", ("-optimize-refs",), *baseline)])
    for label, backend, flags, compiler, runtime in configs:
        out = work / (name + "-" + label)
        out.mkdir(exist_ok=True)
        path = out / ("program." + ("rs" if backend == "rust" else backend))
        path.unlink(missing_ok=True)
        elapsed = []
        for _ in range(count + 1):
            start = time.perf_counter_ns()
            run(out, compiler, "-source", src, "-backend", backend,
                "-graphics-runtime=none", "-output", out / "program", *flags)
            elapsed.append(time.perf_counter_ns() - start)
        metadata[label] = dict(ns=elapsed[1:], bytes=path.stat().st_size)
        if backend == "cpp":
            std = "-std=c++17" if fixture == "dot" else "-std=c++20"
            compile_cmd = ["g++", std, "-O2", "-ffp-contract=off", "-I.",
                           "-I", runtime / "runtime/std/cpp", PERF / "timer.cpp"]
            run(out, *compile_cmd, "-o", "timer")
            cmds[label] = [out / "timer"]
            run(out, *compile_cmd, "-DALLOCATION_PROBE", PERF / "alloc.cpp", "-o", "alloc")
            probes[label] = [out / "alloc"]
        elif backend == "rust":
            run(out, "rustc", "--edition=2021", "-O", "--crate-type=rlib", path,
                "--crate-name", "program", "-o", "libprogram.rlib")
            run(out, "rustc", "--edition=2021", "-O", "--extern", "program=libprogram.rlib",
                PERF / "timer.rs", "-o", "timer")
            cmds[label] = [out / "timer"]
            if label == "rust-refs":
                # Same generated bytes. Isolate LLVM's grouping of independent
                # scalar operations, keeping the caller's build unchanged.
                run(out, "rustc", "--edition=2021", "-O", "-C", "no-vectorize-slp",
                    "--crate-type=rlib", path, "--crate-name", "program", "-o", "libscalar.rlib")
                run(out, "rustc", "--edition=2021", "-O", "--extern", "program=libscalar.rlib",
                    PERF / "timer.rs", "-o", "timer-noslp")
                cmds["rust-refs-noslp"] = [out / "timer-noslp"]
        else:
            js = out / "measured.js"
            js.write_text(path.read_text() + "\n" + (PERF / "timer.js").read_text())
            cmds[backend] = ["node", js]
    # Deliberately use an incomplete final period so seeds change the total.
    result = trials(run, work, name, cmds, (524288 if full else 4096) + 11, count)
    first = result["samples"][0]
    probe_input = f"alloc {first['seed']} {result['rows']}\n".encode()
    result["allocations"] = {}
    for label, cmd in probes.items():
        checksum, calls, size = map(int, run(work, *cmd, data=probe_input).split())
        if checksum != first["checksum"] or min(calls, size) < 0:
            raise ValueError(f"invalid allocation probe for {label}")
        result["allocations"][label] = dict(calls=calls, bytes=size)
    print(name, result["allocations"], flush=True)
    result["generation"] = metadata
    return result
