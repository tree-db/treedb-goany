#!/usr/bin/env python3
"""Run matched MVCC codec trials and write verified raw results and ratios as JSON."""

import argparse
import itertools
import json
import pathlib
import random
import statistics
import struct
import subprocess
import tempfile


CORPUS_SIZE = 2048
BATCH_SIZE = 32
NAMESPACE = b"\0TDBMVCC\x01"
MASK = (1 << 64) - 1
MODES = (
    "append_reused",
    "append_growth",
    "decode_reused",
    "prefix_range",
    "logical_bounds",
    "stage_32",
)
PROFILES = ("mixed", "binary", "sparse", "clustered")
LANGUAGES = ("go", "generated", "hand")


class Digest:
    def __init__(self):
        self.value = 14695981039346656037
        self.output_bytes = 0

    def output(self, first=b"", second=b"", third=b"", number=0, entries=()):
        frame = bytearray(struct.pack("<Q", number))
        for data in (first, second, third):
            frame += struct.pack("<Q", len(data)) + data
            self.output_bytes += len(data)
        frame += struct.pack("<Q", len(entries))
        for entry in entries:
            frame += struct.pack("<QQQ", *entry)
        for byte in frame:
            self.value = ((self.value ^ byte) * 1099511628211) & MASK


def successor(prefix):
    for i in reversed(range(len(prefix))):
        if prefix[i] != 0xff:
            return prefix[:i] + bytes([prefix[i] + 1])
    raise ValueError("prefix has no successor")


def place_zeros(key, offset, profile):
    """Change only zero spacing. Preserve the first byte and all other byte order."""
    step = (len(key) - 1) // 3
    first = 1 + offset % step
    gap = step if profile == "sparse" else 1
    out = bytearray(key[:-3])
    for index in range(3):
        out.insert(first + index * gap, 0)
    return bytes(out)


def fixture(path, seed, profile):
    rng = random.Random(seed)
    digests = {mode: Digest() for mode in MODES}
    buffer = bytearray()
    staged = bytearray()
    entries = []
    key_bytes = payload_bytes = zeros = deletes = 0
    for i in range(CORPUS_SIZE):
        # Model short structured identifiers, medium composite keys, and longer
        # keys. Vary sparse and clustered zero bytes across different records.
        size = rng.choice((8, 12, 16, 20, 24, 24, 32, 40, 48, 64, 80, 112))
        key = bytearray(rng.choices(b"0123456789abcdefghijklmnopqrstuvwxyz", k=size))
        key[0] = rng.choice(b"abcdefgh")
        if profile in ("sparse", "clustered"):
            key = place_zeros(key, i, profile)
            shape = 0
        else:
            shape = rng.randrange(8)
        if shape >= 3:
            for _ in range(1 + size // rng.choice((12, 24, 48))):
                key[rng.randrange(1, size)] = 0
        if shape == 7:
            start = rng.randrange(1, size - 2)
            key[start:start + 3] = b"\0\0\0"
        if shape == 6:
            key[size // 2 - 1] = 0xff
        if profile == "binary":
            # Held-out composite of four big-endian integer identifiers.
            key = bytearray(struct.pack(">QQQQ", rng.getrandbits(12), rng.getrandbits(20),
                                        rng.getrandbits(32), rng.getrandbits(48)))
            size = len(key)
        logical = bytes(key)

        version_prefix = NAMESPACE + logical.replace(b"\0", b"\0\xff") + b"\0\0"
        timestamp = rng.getrandbits(64) or 1
        physical = version_prefix + struct.pack(">Q", timestamp ^ MASK)
        deleted = rng.randrange(8) == 0
        value_length = rng.choice((0, 16, 24, 32, 48, 64, 80, 128, 192, 256, 512))
        payload = b"" if deleted else rng.randbytes(value_length)
        for field in (logical, physical, payload):
            buffer += struct.pack("<H", len(field)) + field
        buffer += struct.pack("<QB", timestamp, deleted)

        for mode in ("append_reused", "append_growth"):
            digests[mode].output(physical)
        digests["decode_reused"].output(logical, number=timestamp)
        digests["prefix_range"].output(version_prefix, version_prefix, version_prefix)
        logical_prefix = NAMESPACE + logical[:size // 2].replace(b"\0", b"\0\xff")
        digests["logical_bounds"].output(logical_prefix, successor(logical_prefix))

        start = len(staged)
        staged += physical
        key_end = len(staged)
        staged += b"\x02" if deleted else b"\x01" + payload
        entries.append((start, key_end, len(staged)))
        if len(entries) == BATCH_SIZE:
            digests["stage_32"].output(staged, number=len(staged), entries=entries)
            staged.clear()
            entries.clear()
        key_bytes += size
        zeros += logical.count(b"\0")
        payload_bytes += len(payload)
        deletes += deleted
    path.write_bytes(buffer)
    return digests, {
        "logical_key_bytes": key_bytes,
        "zero_key_bytes": zeros,
        "payload_bytes": payload_bytes,
        "deletes": deletes,
    }


def run(binary, phase, path, scale, digests):
    command = [str(binary), phase, str(path), str(scale)]
    stdout = subprocess.run(command, text=True, check=True, stdout=subprocess.PIPE).stdout
    records = {}
    for line in stdout.splitlines():
        mode, *fields = line.split()
        if mode in records or mode not in digests:
            raise ValueError(f"{binary}: unexpected workload {mode!r}")
        count, *metrics, checksum, output_bytes, sink = fields
        count = int(count)
        output_bytes = int(output_bytes)
        expected = digests[mode]
        is_stage = mode == "stage_32"
        corpus_ops = CORPUS_SIZE // BATCH_SIZE if is_stage else CORPUS_SIZE
        expected_count = (16384 if is_stage else 262144) if phase == "timing" else 8 * corpus_ops
        if count != expected_count * scale or count % corpus_ops:
            raise ValueError(f"{binary}: mismatched count for {mode}")
        if int(checksum, 16) != expected.value or output_bytes != expected.output_bytes:
            raise ValueError(f"{binary}: mismatched full output for {mode}: {line}")
        # Timed indexing repeats the corpus inputs. Every output field is
        # sampled at i mod field length, so the checksum oracle uses one
        # corpus pass while the live sink is checked across binaries below.
        if phase == "timing":
            elapsed_ns, p99, p99_samples = map(int, metrics)
            if elapsed_ns <= 0 or p99_samples != (8192 * scale if is_stage else 0) or (p99 <= 0 if is_stage else p99 != 0):
                raise ValueError(f"{binary}: invalid timings for {mode}")
            record = {"elapsed_ns": elapsed_ns, "ns_per_op": elapsed_ns / count}
            if p99_samples:
                record.update(p99_batch_ns=p99, p99_samples=p99_samples)
                record["ns_per_mutation"] = elapsed_ns / (count * BATCH_SIZE)
        else:
            calls, allocated_bytes = map(int, metrics)
            if calls < 0 or allocated_bytes < 0:
                raise ValueError(f"{binary}: negative allocation counts for {mode}")
            record = {
                "allocation_calls": calls,
                "allocated_bytes": allocated_bytes,
                "allocation_calls_per_op": calls / count,
                "allocated_bytes_per_op": allocated_bytes / count,
            }
        records[mode] = {
            **record,
            "operations": count,
            "checksum_fnv1a64": checksum,
            "output_bytes_per_corpus": output_bytes,
            "output_bytes": output_bytes * (count // corpus_ops),
            "live_sink": sink,
        }
    if set(records) != set(MODES):
        raise ValueError(f"{binary}: incomplete {phase} output")
    return records


def check_reuse(records, language, seed=None):
    for mode in MODES:
        if mode == "append_growth":
            continue
        calls = records[mode]["allocation_calls"]
        size = records[mode]["allocated_bytes"]
        if calls or size:
            raise ValueError(
                f"{language}: {mode} allocated {calls} call(s), {size} bytes "
                f"on reused input at seed {seed}"
            )


def observed(values):
    samples = tuple(values)
    return {"median": statistics.median(samples), "min": min(samples), "max": max(samples)}


def summarize(trials, languages):
    result = {}
    for mode in MODES:
        result[mode] = {
            "ns_per_op": {
                language: observed(t["timing"][language][mode]["ns_per_op"] for t in trials)
                for language in languages
            },
            "median_allocation_calls_per_op": {
                language: statistics.median(t["alloc"][language][mode]["allocation_calls_per_op"] for t in trials)
                for language in languages
            },
            "median_allocated_bytes_per_op": {
                language: statistics.median(t["alloc"][language][mode]["allocated_bytes_per_op"] for t in trials)
                for language in languages
            },
            "paired_ratios": {},
        }
        if mode == "stage_32":
            result[mode]["p99_batch_ns"] = {
                language: observed(t["timing"][language][mode]["p99_batch_ns"] for t in trials)
                for language in languages
            }
        comparisons = [("generated", "go"), ("hand", "go"), ("generated", "hand")]
        if "prior" in languages:
            comparisons += [("prior", "go"), ("generated", "prior")]
        for numerator, denominator in comparisons:
            metrics = ("ns_per_op", "p99_batch_ns") if mode == "stage_32" else ("ns_per_op",)
            ratios = {
                metric: observed(
                    t["timing"][numerator][mode][metric] / t["timing"][denominator][mode][metric]
                    for t in trials
                )
                for metric in metrics
            }
            result[mode]["paired_ratios"][f"{numerator}_over_{denominator}"] = ratios
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("go", type=pathlib.Path)
    parser.add_argument("generated", type=pathlib.Path)
    parser.add_argument("hand", type=pathlib.Path)
    parser.add_argument("--gen-alloc", required=True, type=pathlib.Path)
    parser.add_argument("--hand-alloc", required=True, type=pathlib.Path)
    parser.add_argument("--prior", type=pathlib.Path)
    parser.add_argument("--prior-alloc", type=pathlib.Path)
    parser.add_argument("--trials", type=int, default=9)
    parser.add_argument("--scale", type=int, default=1)
    parser.add_argument("--profile", choices=PROFILES, default="mixed")
    args = parser.parse_args()
    if args.trials < 1 or args.scale < 1:
        parser.error("trials and scale must be positive")

    if (args.prior is None) != (args.prior_alloc is None):
        parser.error("--prior and --prior-alloc are required together")
    languages = LANGUAGES + ("prior",) if args.prior else LANGUAGES
    timed = {language: getattr(args, language).resolve(strict=True) for language in languages}
    counted = {
        "go": timed["go"],
        "generated": args.gen_alloc.resolve(strict=True),
        "hand": args.hand_alloc.resolve(strict=True),
    }
    if args.prior:
        counted["prior"] = args.prior_alloc.resolve(strict=True)
    if any(timed[language] == counted[language] for language in languages[1:]):
        parser.error("Rust timing and allocation binaries must be distinct")
    orders = tuple(
        order[i:] + order[:i]
        for order in (languages, languages[::-1])
        for i in range(len(languages))
    )
    seeds = random.Random(0x5444424d564343)
    trials = []
    with tempfile.TemporaryDirectory(prefix=".mvcc-bench-", dir=pathlib.Path.cwd()) as directory:
        path = pathlib.Path(directory) / "corpus.bin"
        for order in itertools.islice(itertools.cycle(orders), args.trials):
            seed = seeds.getrandbits(64)
            digests, sizes = fixture(path, seed, args.profile)
            timing, alloc = {}, {}
            for language in order:
                timing[language] = run(timed[language], "timing", path, args.scale, digests)
            for language in reversed(order):
                alloc[language] = run(counted[language], "alloc", path, args.scale, digests)
                check_reuse(alloc[language], language, seed)
            for phase in (timing, alloc):
                for mode in MODES:
                    if len({phase[language][mode]["live_sink"] for language in languages}) != 1:
                        raise ValueError(f"mismatched live output for seed {seed}, workload {mode}")
            trials.append({
                "seed": seed,
                "timing_order": list(order),
                "allocation_order": list(reversed(order)),
                "input": sizes,
                "timing": timing,
                "alloc": alloc,
            })

    print(json.dumps({
        "configuration": {
            "keys_per_corpus": CORPUS_SIZE,
            "profile": args.profile,
            "mutations_per_stage": BATCH_SIZE,
            "trial_count": args.trials,
            "scale": args.scale,
            "timing_binaries": {language: str(timed[language]) for language in languages},
            "allocation_binaries": {language: str(counted[language]) for language in languages},
            "go_allocation_bytes": "runtime TotalAlloc, rounded to allocation size classes",
            "rust_allocation_bytes": "requested allocation and reallocation bytes",
            "stage_scope": "two passes, reused admitted buffers, entry offsets, no DB state",
            "stage_payload_copies": "one per live payload, by driver inspection",
            "stage_extra_full_buffer_copies_in_driver": 0,
            "p99_scope": "individual batch timing in a separate pass with clock overhead",
            "prefix_range_scope": "strict prefix, affinity on prefix-only lower, exact range with alternating start form",
        },
        "summary": summarize(trials, languages),
        "trials": trials,
    }, indent=2))


if __name__ == "__main__":
    main()
