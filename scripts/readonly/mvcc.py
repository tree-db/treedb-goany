"""Replay the TreeDB MVCC codec against independent Go and Rust clients."""

import argparse
from difflib import ndiff
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile

DRIVERS = Path(__file__).resolve().with_name("mvcc")
CODEC = Path("internal/mvcckey/codec.go")
GOLDEN = CODEC.parent / "testdata/codec_v1_golden.json"
CALLER = Path("engine/caching/cow_logical_input.go")
HISTORY = (
    ("initial", "18cf173b10852dc2c1d1ea8de3f2e3f481d6ab36"),
    ("physical", "25db6252ab5a6e69eb589fce74145f7ab84fdca3"),
    ("canonical", "45458af7400f256e0d4bcce56dccc2d14b614e89"),
)
HISTORY_CODEC = Path("TreeDB") / CODEC
HISTORICAL_RANGE_RULE = (
    "if !suffix.is_empty() && (suffix.len() != TIMESTAMP_SIZE || suffix == &[0xff; TIMESTAMP_SIZE]) {"
)
PHYSICAL_RANGE_RULE = "if suffix.len() != TIMESTAMP_SIZE || suffix == &[0xff; TIMESTAMP_SIZE] {"
ENV = {k: v for k, v in os.environ.items() if k not in (
    "GOOS", "GOARCH", "GOEXPERIMENT", "GOTOOLCHAIN", "GIT_DIR", "GIT_WORK_TREE"
)}
ENV.update(GOENV="off", GOWORK="off", GOMAXPROCS="1", GOFLAGS="-p=1 -trimpath")


def call(*command, cwd=None, cgo=False):
    env = ENV | {"CGO_ENABLED": str(int(cgo))}
    return subprocess.check_output(command, cwd=cwd, env=env, stderr=subprocess.PIPE)


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n")


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def archived_codec(repo, revision):
    git = ("git", "--no-replace-objects", "-C", str(repo))
    resolved = call(*git, "rev-parse", "--verify", f"{revision}^{{commit}}").decode().strip()
    if resolved != revision:
        raise ValueError(f"expected historical commit {revision}, got {resolved}")
    return call(*git, "cat-file", "blob", f"{revision}:{HISTORY_CODEC}")


def historical_hand(text, semantics):
    if semantics == "canonical":
        return text
    if text.count(HISTORICAL_RANGE_RULE) != 1:
        raise ValueError("hand port's historical range rule could not be located")
    text = text.replace(HISTORICAL_RANGE_RULE, PHYSICAL_RANGE_RULE)
    if semantics == "initial":
        start = text.index("/// Returns the prefix through")
        end = text.index("pub fn append_namespace_lower")
        text = text[:start] + text[end:]
    return text


def line_delta(before, after):
    diff = tuple(ndiff(before.splitlines(), after.splitlines()))
    return {
        "added": sum(line.startswith("+ ") for line in diff),
        "removed": sum(line.startswith("- ") for line in diff),
    }


def source_delta(before, after):
    return {key: line_delta(before[key], after[key]) for key in ("go", "hand", "generated")} | {
        "manual_generated_edits": 0,
    }


def compatible_delta(before, after):
    if before["generated"] == after["generated"]:
        raise ValueError("compatible-change experiment produced identical generated Rust")
    return source_delta(before, after)


def install_codec(tree, name, source):
    package = tree / "internal" / f"mvcc_{name}"
    package.mkdir()
    (package / "codec.go").write_bytes(source)
    return package


def compile_go(tree, package, sources, binary):
    import_path = "treedb.dev/" + package.relative_to(tree).as_posix()
    target = tree / "cmd" / f"mvcc_harness_{package.name}_{binary.name}"
    target.mkdir()
    for name in sources:
        if name == "no_prefixes":
            text = "package main\nfunc prefixes([]byte, []byte, func([]byte, uint64, error)) {}\n"
        else:
            text = (DRIVERS / f"{name}.go.txt").read_text()
        (target / f"{name}.go").write_text(text.replace("treedb.dev/internal/mvcckey", import_path))
    call("go", "build", "-mod=readonly", "-o", binary,
         "./" + target.relative_to(tree).as_posix(), cwd=tree)


def generate(tool, package, exports, output):
    return call(
        tool, "-library", "-library-bytes", "-backend", "rust", "-exports",
        ",".join(exports), "-source", package, "-output", output,
    )


def check_rejection(tree, tool, work, out):
    source = (
        b"package mvcckey\n"
        b"func Unsupported(key []byte) map[string][]byte { return map[string][]byte{\"k\": key} }\n"
    )
    package = install_codec(tree, "unsupported", source)
    output = work / "rejected"
    emitted = output.with_suffix(".rs")
    sentinel = b"existing output\n"
    emitted.write_bytes(sentinel)
    try:
        generate(tool, package, ("Unsupported",), output)
    except subprocess.CalledProcessError as error:
        diagnostic = (error.stdout + error.stderr).decode(errors="replace")
        if not diagnostic.strip():
            raise ValueError("unsupported selection returned no diagnostic") from error
        (out / "rejected.log").write_text(diagnostic)
        if emitted.read_bytes() != sentinel:
            raise ValueError("rejected selection modified an existing output") from error
    else:
        raise ValueError("Goany admitted an unsupported map result")


def compile_rust(work, driver, binary, *flags):
    source = work / f"{driver}.rs"
    shutil.copyfile(DRIVERS / source.name, source)
    call("rustc", "--edition=2021", "-O", "-A", "dead_code", *flags, source, "-o", binary)


def stage_rust_client(work, name, source, abi):
    # Compile each client in its own module tree. Both compiler revisions can
    # use generated.rs with the same adapter without replacing either source.
    client = work / f"client-{name}"
    client.mkdir()
    shutil.copyfile(DRIVERS / "overlap.rs", client / "overlap.rs")
    if abi == "goany":
        shutil.copyfile(source, client / "generated.rs")
        shutil.copyfile(DRIVERS / "generated_adapter.rs", client / "codec.rs")
    elif abi == "experiment":
        shutil.copyfile(source, client / "codec.rs")
    else:
        raise ValueError(f"unknown client ABI {abi}")
    return client


def build_revision(tree, package, tool, hand, semantics, work, out, rows, measure,
                   prior=None, prior_abi="goany"):
    from verify import CALLS, INITIAL_CALLS, verify

    work.mkdir()
    out.mkdir()
    exports = INITIAL_CALLS if semantics == "initial" else CALLS
    rust = work / "generated.rs"
    generate(tool, package, exports, rust.with_suffix(""))
    generate(tool, package, exports, work / "repeated")
    emitted = rust.read_bytes()
    if not emitted or emitted != (work / "repeated.rs").read_bytes():
        raise ValueError(f"{out.name}: repeated generation produced different Rust")
    shutil.copyfile(rust, out / rust.name)

    oracle_parts = ("oracle", "no_prefixes" if semantics == "initial" else "prefixes")
    binaries = {name: work / name for name in ("go", "generated", "hand")}
    compile_go(tree, package, oracle_parts, binaries["go"])
    range_flags = ("--cfg", "has_ranges") if semantics != "initial" else ()
    hand_path = work / "hand.rs"
    hand_path.write_text(hand)
    clients = {"generated": (rust, "goany"), "hand": (hand_path, "experiment")}
    if prior:
        binaries["prior"] = work / "prior"
        clients["prior"] = (prior, prior_abi)
    evidence = {}
    for name, (source, abi) in clients.items():
        client = stage_rust_client(work, name, source, abi)
        flags = range_flags + (("--cfg", "generated_codec") if abi == "goany" else ())
        compile_rust(client, "check", binaries[name], *flags, "--cfg", "parity_client")
        (out / f"overlap-{name}.log").write_bytes(call(binaries[name], "overlap"))
        if measure:
            for phase, alloc in (("timing", ()), ("alloc", ("--cfg", "count_alloc"))):
                binary = work / f"bench-{name}-{phase}"
                compile_rust(client, "bench", binary, *range_flags, *alloc)
                evidence[f"{name}_{phase}"] = binary
        staged = client / ("generated.rs" if abi == "goany" else "codec.rs")
        if staged.read_bytes() != source.read_bytes():
            raise ValueError(f"{name}: source changed during compilation")
    verify(rows, binaries, semantics, out)
    if measure:
        evidence["go"] = work / "bench-go"
        compile_go(tree, package, ("bench",), evidence["go"])
    if rust.read_bytes() != emitted:
        raise ValueError("generated code was modified during verification")
    source = (package / "codec.go").read_text()
    go_funcs = set(re.findall(r"(?m)^func (\w+)\(", source))
    declarations = set(re.findall(r"(?m)^(?:pub )?fn (\w+)(?:\(|<)", emitted.decode()))
    expected_names = {name if name in exports else "internal_" + name for name in go_funcs}
    missing = sorted(expected_names - declarations)
    if missing:
        raise ValueError(f"{out.name}: missing codec function definitions {missing}")
    if not set(exports) <= declarations:
        raise ValueError(f"{out.name}: missing Go export names in emitted Rust")
    metadata = {
        "go_sha256": sha256(package / "codec.go"),
        "hand_sha256": sha256(hand_path),
        "generated_sha256": sha256(rust),
        "functions": sorted(go_funcs),
        "exports": list(exports),
        "lines": {"go": len(source.splitlines()), "hand": len(hand.splitlines()),
                  "generated": len(emitted.splitlines())},
    }
    write_json(out / "source.json", metadata)
    return {"go": source, "hand": hand, "generated": emitted.decode()}, evidence


BENCH_NAMES = {"go", "generated_timing", "generated_alloc", "hand_timing", "hand_alloc"}


def check_bundle(root, evidence, host):
    if evidence["host"] == host:
        raise ValueError("replay requires a different host")
    hashes = evidence["binaries_sha256"]
    if set(hashes) not in (BENCH_NAMES, BENCH_NAMES | {"prior_timing", "prior_alloc"}):
        raise ValueError("incomplete or unexpected benchmark binary set")
    binaries = {name: root / name for name in hashes}
    for name, path in binaries.items():
        if sha256(path) != hashes[name]:
            raise ValueError(f"benchmark executable changed: {name}")
    return binaries


def work_signature(trial):
    # Compare full output checks and the actual timed sinks, not elapsed times.
    signature = {key: trial[key] for key in ("seed", "input", "timing_order", "allocation_order")}
    for phase in ("timing", "alloc"):
        signature[phase] = {
            (client, mode): (row["operations"], row["checksum_fnv1a64"], row["live_sink"],
                             row["output_bytes"], row.get("p99_samples"))
            for client, modes in trial[phase].items() for mode, row in modes.items()
        }
    return signature


def replay(args, tmp, out):
    import bench

    source = args.replay.absolute()
    manifest = source / "manifest.json"
    first = json.loads(manifest.read_text())["performance"]
    if first["driver_sha256"] != sha256(DRIVERS / "bench.py"):
        raise ValueError("benchmark driver changed")
    binaries = check_bundle(source / "bin", first, platform.node())
    second = compare_performance(args, binaries, tmp, out)
    if first["binaries_sha256"] != second["binaries_sha256"]:
        raise ValueError("benchmark binaries changed during replay")
    for profile in bench.PROFILES:
        name = f"bench-{profile}.json"
        before, after = (json.loads((base / name).read_text()) for base in (source, out))
        if ([work_signature(t) for t in before["trials"]] !=
                [work_signature(t) for t in after["trials"]]):
            raise ValueError(f"{profile}: cross-host workload or output changed")
    write_json(out / "manifest.json", {
        "first_manifest_sha256": sha256(manifest), "first_host": first["host"],
        "performance": second,
    })


def compare_performance(args, binaries, work, out):
    import bench

    command = [
        "taskset", "-c", str(args.cpu), sys.executable, DRIVERS / "bench.py",
        binaries["go"], binaries["generated_timing"], binaries["hand_timing"],
        "--gen-alloc", binaries["generated_alloc"], "--hand-alloc", binaries["hand_alloc"],
    ]
    if "prior_timing" in binaries:
        command += ["--prior", binaries["prior_timing"], "--prior-alloc", binaries["prior_alloc"]]
    budgets = {}
    for profile in bench.PROFILES:
        data = call(*command, "--profile", profile, cwd=work)
        (out / f"bench-{profile}.json").write_bytes(data)
        summary = json.loads(data)["summary"]
        budgets[profile] = {
            mode: {
                measure: value["median"] <= 1.05
                for measure, value in summary[mode]["paired_ratios"]["generated_over_go"].items()
            }
            for mode in bench.MODES
        }
    return {
        "driver_sha256": sha256(DRIVERS / "bench.py"),
        "cpu": args.cpu, "host": platform.node(), "machine": platform.machine(),
        "processor": platform.processor(), "kernel": platform.release(),
        "cpu_info": call("lscpu").decode(), "timing_budget": budgets,
        "binaries_sha256": {name: sha256(path) for name, path in binaries.items()},
    }


def run(args):
    from baseline import archive, parse_pins, MANIFEST, ENGINE, COMPILER

    sys.path.insert(0, str(DRIVERS))
    from verify import corpus, history_witnesses

    output = args.output.absolute()
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    with tempfile.TemporaryDirectory(prefix=".mvcc-", dir=output.parent) as directory:
        tmp = Path(directory)
        tree, compiler, out = tmp / "tree", tmp / "compiler", tmp / "results"
        out.mkdir()
        if args.replay:
            replay(args, tmp, out)
            out.rename(output)
            print(f"Matched benchmark replay passed. Check timing_budget in {output}/manifest.json")
            return
        pins = parse_pins(MANIFEST.read_text())
        archive(args.engine, pins[ENGINE], tree)
        archive(args.compiler, pins[COMPILER], compiler)
        call("make", "-C", "compiler/astyle", "-f", "Makefile.cgo", cwd=compiler, cgo=True)
        tool = tmp / "goany"
        call("go", "build", "-mod=readonly", "-o", tool, "./cmd", cwd=compiler, cgo=True)
        frozen = sha256(tool)
        rows = corpus(tree / GOLDEN)
        current = tree / CODEC
        native = tree / CODEC.parent
        (out / "go-tests.log").write_bytes(call("go", "test", "-count=1", "./internal/mvcckey", cwd=tree))
        alias = tmp / "go-overlap"
        compile_go(tree, native, ("alias",), alias)
        (out / "overlap-go.log").write_bytes(call(alias))
        check_rejection(tree, tool, tmp, out)
        hand = (DRIVERS / "hand.rs").read_text()
        deltas = {}
        past = None
        if args.history:
            witnesses = history_witnesses(rows)
            for semantics, revision in HISTORY:
                content = archived_codec(args.history, revision)
                if semantics == "canonical" and content != current.read_bytes():
                    raise ValueError("expected final historical codec to match the current pin")
                label = f"history-{semantics}"
                package = install_codec(tree, semantics, content)
                revised, _ = build_revision(
                    tree, package, tool, historical_hand(hand, semantics), semantics,
                    tmp / label, out / label, rows, False,
                )
                if past:
                    deltas[label] = source_delta(past, revised)
                past = revised

        sources, binaries = build_revision(
            tree, native, tool, hand, "canonical", tmp / "current", out / "current",
            rows, args.cpu is not None, args.prior_generated, args.prior_abi,
        )
        metadata = {
            "pins": pins,
            "go_version": call("go", "version").decode().strip(),
            "rustc_version": call("rustc", "--version").decode().strip(),
            "python_version": platform.python_version(),
            "go_flags": ENV["GOFLAGS"],
            "compiler_binary_sha256": frozen,
            "stage_reference_sha256": sha256(tree / CALLER),
            "historical_source": str(HISTORY_CODEC),
            "history": dict(HISTORY) if args.history else {},
            "deltas": deltas,
        }
        if args.history:
            metadata["prefix_only_history_witnesses"] = witnesses
            old = json.loads((out / "history-physical/parity.json").read_text())
            new = json.loads((out / "history-canonical/parity.json").read_text())
            if new["accepted_ranges"] - old["accepted_ranges"] != witnesses:
                raise ValueError("historical codec replay missed prefix-only lower bounds")
        if args.prior_generated:
            metadata["prior_generated_sha256"] = sha256(args.prior_generated)
            metadata["prior_abi"] = args.prior_abi
        if args.change_source:
            source = args.change_source.read_bytes()
            if source == current.read_bytes():
                raise ValueError("compatible-change experiment supplied the original Go source")
            changed = install_codec(tree, "change", source)
            revised, _ = build_revision(
                tree, changed, tool, args.change_hand.read_text(), "canonical",
                tmp / "change", out / "change", rows, False,
            )
            deltas["compatible-change"] = compatible_delta(sources, revised)
        if args.cpu is not None:
            metadata["performance"] = compare_performance(args, binaries, tmp, out)
            if args.keep_binaries:
                (out / "bin").mkdir()
                for name, path in binaries.items():
                    shutil.copy(path, out / "bin" / name)
        if sha256(tool) != frozen:
            raise ValueError("the compiler changed during replay")
        write_json(out / "manifest.json", metadata)
        out.rename(output)
    print(f"MVCC codec parity and source replay passed. Evidence at {output}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", type=Path, help="TreeDB Git repository")
    parser.add_argument("--compiler", type=Path, help="Goany Git repository")
    parser.add_argument("--output", type=Path, required=True, help="new evidence directory")
    parser.add_argument("--history", type=Path, help="gomap Git repository containing the codec history")
    parser.add_argument("--change-source", type=Path, help="separately authored compatible Go source")
    parser.add_argument("--change-hand", type=Path, help="independent hand port of the compatible change")
    parser.add_argument("--prior-generated", type=Path,
                        help="untouched prior emitted Rust, checked before timing")
    parser.add_argument("--prior-abi", choices=("goany", "experiment"), default="goany",
                        help="select experiment for the older lowercase codec API")
    parser.add_argument("--cpu", type=int, help="leased Linux CPU to run nine paired trials per profile")
    parser.add_argument("--keep-binaries", action="store_true", help="retain measured clients for replay")
    parser.add_argument("--replay", type=Path, help="trusted results directory from a first host")
    args = parser.parse_args()
    if args.replay:
        if args.cpu is None or any((args.engine, args.compiler, args.history, args.prior_generated,
                                   args.change_source, args.change_hand, args.keep_binaries)):
            parser.error("--replay requires only --cpu and --output")
    elif not args.engine or not args.compiler:
        parser.error("supply --engine and --compiler for generation")
    if args.keep_binaries and args.cpu is None:
        parser.error("--keep-binaries requires --cpu")
    if args.prior_abi == "experiment" and not args.prior_generated:
        parser.error("--prior-abi experiment requires --prior-generated")
    if (args.change_source is None) != (args.change_hand is None):
        parser.error("--change-source and --change-hand are required together")
    if args.cpu is not None and (args.cpu < 0 or sys.platform != "linux"):
        parser.error("--cpu requires a Linux CPU index")
    try:
        run(args)
    except subprocess.CalledProcessError as error:
        sys.stderr.write(error.stderr.decode(errors="replace"))
        raise


if __name__ == "__main__":
    main()
