"""Compare the compiled codec clients and check independent wire invariants."""

import collections
import hashlib
import json
import random
import subprocess

NAMESPACE = b"\0TDBMVCC\1"
MAX_KEY = 65535
MAX_TIMESTAMP = (1 << 64) - 1
CALLS = (
    "EncodedLen", "Encode", "Append", "Decode", "DecodeAppend", "InNamespace",
    "VersionAffinityPrefix", "VersionPrefix", "ExactVersionRange",
    "AppendNamespaceLower", "AppendNamespaceUpper", "AppendLogicalPrefixLower",
    "AppendLogicalPrefixUpper", "AppendKeyVersionsLower", "AppendKeyVersionsUpper",
)
INITIAL_CALLS = CALLS[:6] + CALLS[9:]


def version_prefix(key):
    return NAMESPACE + key.replace(b"\0", b"\0\xff") + b"\0\0"


def corpus(golden):
    rng = random.Random(9879732)
    rows = []

    def row(logical, timestamp, mode=0, override=None):
        prefix = version_prefix(logical)
        physical = prefix + (MAX_TIMESTAMP - timestamp).to_bytes(8, "big")
        start, end = physical, prefix[:-1] + b"\1"
        if mode == 1:
            start = prefix
        if mode == 2:
            end = end[:-1] + b"\2"
        if mode == 3:
            start = physical[:rng.randrange(len(physical))]
        if mode == 4:
            start = physical + b"\0"
        if mode == 5:
            start = b"\1" + physical[1:]
        if mode == 6:
            start = NAMESPACE + b"\0\xab" + physical[len(NAMESPACE):]
        if mode == 7:
            start = rng.randbytes(len(physical))
        if mode == 8:
            end = end[:-1]
        if mode == 9:
            start = prefix + b"\xff" * 8
        rows.append((timestamp, logical, start if override is None else override, end, physical))

    for case in json.loads(golden.read_text())["cases"]:
        row(bytes.fromhex(case["logical_hex"]), case["timestamp"])
        if rows[-1][-1].hex() != case["physical_hex"]:
            raise ValueError("independent encoder disagrees with pinned golden vectors")
    keys = [b"", b"a", b"a\0", b"a\0b", b"\xff" * 31, bytes(range(256))]
    for key in keys + [bytes([i]) for i in range(256)]:
        for timestamp in (0, 1, 2, 1 << 63, MAX_TIMESTAMP):
            row(key, timestamp)
    for i in range(3072):
        size = rng.choice((0, 1, 2, 3, 7, 16, 32, 64, 128, 255, 511))
        key = rng.randbytes(size) if i % 3 else bytes(rng.choices((0, 0, 0, 1, 255, 33), k=size))
        row(key, rng.getrandbits(64), rng.randrange(10))
    for byte, size in ((b"X", 65516), (b"\0", 32758), (b"\xff", 65526), (b"\0", 32763)):
        for delta in (-1, 0, 1):
            row(byte * (size + delta), 1, 1)
            row(byte * (size + delta), MAX_TIMESTAMP)
    for suffix in (b"\0\0" + b"a" * 65536, b"\0", b"", b"\xff" * 65536, b"\0\xff", b"\0\0"):
        row(b"", 1, override=NAMESPACE + suffix)
    # Exercise every truncation at the marker, body, escaped and timestamp boundaries.
    key = b"a\0b\xff"
    physical = version_prefix(key) + (MAX_TIMESTAMP - 1).to_bytes(8, "big")
    for size in range(len(physical)):
        row(key, 1, override=physical[:size])
    return rows


def compare(go, candidate, language, calls=CALLS):
    if len(go) != len(candidate):
        raise ValueError(f"{language}: expected {len(go)} rows, got {len(candidate)}")
    for i, (expected, actual) in enumerate(zip(go, candidate)):
        expected_fields, actual_fields = expected.split(), actual.split()
        if expected_fields != actual_fields:
            for call, want, got in zip(calls, expected_fields, actual_fields):
                if want != got:
                    raise ValueError(f"{language}: case {i} {call} mismatch, "
                                     f"expected {want[:64]!r}, got {got[:64]!r}")
            raise ValueError(f"{language}: case {i} field count mismatch")


def exact_prefix(start, end, semantics):
    # The canonical exclusive upper bound is the lower prefix with its final
    # terminator byte incremented. Decode the body independently of the Go scan.
    lower = end[:-1] + b"\0"
    if (not end.endswith(b"\0\1") or not lower.startswith(NAMESPACE)
            or len(lower) + 8 > MAX_KEY or not start.startswith(lower)):
        return b""
    body = lower[len(NAMESPACE):-2]
    if version_prefix(body.replace(b"\0\xff", b"\0")) != lower:
        return b""
    suffix = start[len(lower):]
    has_timestamp = len(suffix) == 8 and suffix != b"\xff" * 8
    is_prefix_only = not suffix and semantics == "canonical"
    if has_timestamp or is_prefix_only:
        return lower
    return b""


def history_witnesses(rows):
    # A replay against the same expected output for both revisions would
    # let a frozen implementation pass without tracking the Go change.
    changed = 0
    for _, _, start, end, _ in rows:
        previous = exact_prefix(start, end, "physical")
        current = exact_prefix(start, end, "canonical")
        if previous != current:
            if previous or not current or current != start:
                raise ValueError("unexpected historical range difference")
            changed += 1
    if not changed:
        raise ValueError("no prefix-only lower bounds distinguish the historical revisions")
    return changed


def result(value, number, error=0):
    return f"{value.hex()}/{number}/{error}".encode()


def reference_fields(row, semantics):
    """Derive each client field from the wire format, including error precedence."""
    timestamp, logical, start, end, physical = row
    dst = b"\x07\xff"
    too_large = len(physical) > MAX_KEY
    encode_error = 1 if not timestamp else 2 if too_large else 0
    encoded = b"" if encode_error else physical
    fields = [
        b"0/2" if too_large else f"{len(physical)}/0".encode(),
        result(encoded, 0, encode_error),
        result(dst + encoded, 0, encode_error),
    ]

    # Decode the actual start bytes, which need not correspond to logical.
    # Round-tripping the escapes rejects lone NULs and invalid escape pairs.
    in_namespace = start.startswith(NAMESPACE)
    body, terminator, suffix = start[len(NAMESPACE):].partition(b"\0\0")
    decoded = body.replace(b"\0\xff", b"\0")
    affinity = NAMESPACE + body + terminator
    if not in_namespace or not terminator or version_prefix(decoded) != affinity:
        affinity = b""
    decoded_timestamp = 0
    if len(start) > MAX_KEY:
        error = 2
    elif not in_namespace:
        error = 3
    elif not affinity or len(suffix) != 8:
        error = 4
    else:
        decoded_timestamp = MAX_TIMESTAMP - int.from_bytes(suffix, "big")
        error = 0 if decoded_timestamp else 1
    if error:
        decoded = b""
    fields.extend((
        result(decoded, decoded_timestamp, error),
        result(dst + decoded, decoded_timestamp, error),
        b"true" if in_namespace else b"false",
    ))
    if semantics != "initial":
        exact = exact_prefix(start, end, semantics)
        fields.extend((
            result(affinity, int(bool(affinity))),
            result(b"" if error else affinity, int(not error)),
            result(exact, int(bool(exact))),
        ))

    # Only the exact-key bounds must leave room for a timestamp.
    prefix = version_prefix(logical)
    for lower, reserved in ((NAMESPACE, 0), (prefix[:-2], 0), (prefix, 8)):
        if len(lower) + reserved > MAX_KEY:
            fields.extend([result(dst, 0, 2)] * 2)
            continue
        stem = lower.rstrip(b"\xff")
        upper = stem[:-1] + bytes([stem[-1] + 1])
        fields.extend((result(dst + lower, 0), result(dst + upper, 0)))
    return fields


def validate(rows, go, semantics):
    calls = INITIAL_CALLS if semantics == "initial" else CALLS
    if len(go) != 2 * len(rows):
        raise ValueError(f"Go oracle returned {len(go)} rows for {2 * len(rows)} inputs")
    ordered = set()
    accepted = 0
    statuses = collections.Counter()
    digest = hashlib.sha256()
    for i, row in enumerate(rows):
        timestamp, logical, _, _, physical = row
        fields = go[2 * i].split()
        if len(fields) != len(calls) or fields != go[2 * i + 1].split():
            raise ValueError(f"Go oracle: case {i} missing fields or capacity-dependent result")
        expected = reference_fields(row, semantics)
        for call, want, got in zip(calls, expected, fields, strict=True):
            if want != got:
                raise ValueError(f"Go oracle: case {i} {call} mismatch, "
                                 f"expected {want[:64]!r}, got {got[:64]!r}")
        line = b" ".join(expected) + b" "
        if i:
            digest.update(b"\n")
        digest.update(line)
        digest.update(b"\n")
        digest.update(line)
        if timestamp and len(physical) <= MAX_KEY:
            ordered.add((logical, -timestamp, physical))
        statuses[int(fields[3].split(b"/")[2])] += 1
        if semantics != "initial" and fields[CALLS.index("ExactVersionRange")] != b"/0/0":
            accepted += 1
    if sorted(ordered) != sorted(ordered, key=lambda item: item[2]) or set(statuses) != set(range(5)):
        raise ValueError("input ordering or error coverage check failed")
    return {
        "cases": len(go),
        "ordered_keys": len(ordered),
        "decode_statuses": dict(statuses),
        "accepted_ranges": accepted,
        "independent_output_sha256": digest.hexdigest(),
    }


def verify(rows, binaries, semantics, out):
    payload = "".join(f"{t} {key.hex()} {start.hex()} {end.hex()} {spare}\n"
                      for t, key, start, end, _ in rows for spare in (0, 1)).encode()
    go = subprocess.check_output([binaries["go"]], input=payload).splitlines()
    results = validate(rows, go, semantics)
    results["input_sha256"] = hashlib.sha256(payload).hexdigest()
    results["go_output_sha256"] = hashlib.sha256(b"\n".join(go)).hexdigest()
    calls = INITIAL_CALLS if semantics == "initial" else CALLS
    for language in binaries:
        if language == "go":
            continue
        candidate = subprocess.check_output([binaries[language]], input=payload).splitlines()
        compare(go, candidate, language, calls)
        results[f"{language}_output_sha256"] = hashlib.sha256(b"\n".join(candidate)).hexdigest()
    (out / "parity.json").write_text(json.dumps(results, indent=2) + "\n")
    return results
