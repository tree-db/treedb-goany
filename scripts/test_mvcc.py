import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

DRIVERS = Path(__file__).resolve().parent / "readonly" / "mvcc"


def load(name):
    path = DRIVERS.with_suffix(".py") if name == "runner" else DRIVERS / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"mvcc_{name}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class MVCCRegressionTests(unittest.TestCase):
    def test_modified_result_byte_is_detected(self):
        verify = load("verify")
        with self.assertRaisesRegex(ValueError, "case 0.*Append.*mismatch"):
            verify.compare([b"1/0 01/0/0 07ff01/0/0"],
                           [b"1/0 01/0/0 07ff00/0/0"], "generated")

    def test_shared_wrong_answers_are_detected_for_each_call(self):
        verify = load("verify")
        prefix = verify.version_prefix(b"a\0")
        physical = prefix + b"\xff" * 7 + b"\xfe"
        case = (1, b"a\0", physical, prefix[:-1] + b"\1", physical)
        for semantics in ("initial", "physical", "canonical"):
            calls = verify.INITIAL_CALLS if semantics == "initial" else verify.CALLS
            for index, call in enumerate(calls):
                with self.subTest(semantics=semantics, call=call):
                    fields = verify.reference_fields(case, semantics)
                    self.assertEqual(len(fields), len(calls))
                    fields[index] = b"wrong"
                    shared = [b" ".join(fields)] * 2
                    with self.assertRaisesRegex(ValueError, f"case 0 {call} mismatch"):
                        verify.validate([case], shared, semantics)

    def test_affinity_can_survive_a_decode_failure(self):
        verify = load("verify")
        prefix = verify.version_prefix(b"a\0")
        for start, error, affinity in (
                (prefix, 4, True),
                (prefix + b"\xff" * 8, 1, True),
                (prefix + bytes(65536), 2, True),
                (b"X" + bytes(65536), 2, False),
                (b"X" + prefix, 3, False),
                (verify.NAMESPACE + b"\0\x02\0\0" + bytes(8), 4, False)):
            case = (1, b"", start, prefix[:-1] + b"\1", verify.version_prefix(b"") + bytes(8))
            fields = verify.reference_fields(case, "canonical")
            self.assertEqual(fields[3], f"/0/{error}".encode())
            self.assertEqual(fields[4], f"07ff/0/{error}".encode())
            self.assertEqual(fields[6], verify.result(prefix, 1) if affinity else b"/0/0")
            self.assertEqual(fields[7], b"/0/0")

    def test_prefix_successor_and_full_version_have_distinct_limits(self):
        verify = load("verify")
        key = b"\xff" * (verify.MAX_KEY - len(verify.NAMESPACE))
        prefix = verify.version_prefix(key)
        case = (0, key, prefix, prefix[:-1] + b"\1", prefix + b"\xff" * 8)
        fields = verify.reference_fields(case, "canonical")
        self.assertEqual(fields[:3], [b"0/2", b"/0/1", b"07ff/0/1"])
        self.assertEqual(fields[-3], b"07ff005444424d56434302/0/0")
        self.assertEqual(fields[-2:], [b"07ff/0/2"] * 2)

    def test_reused_stage_allocation_is_detected(self):
        bench = load("bench")
        records = {mode: {"allocation_calls": 0, "allocated_bytes": 0} for mode in bench.MODES}
        records["stage_32"]["allocation_calls"] = 1
        with self.assertRaisesRegex(ValueError, "generated.*stage_32.*allocated"):
            bench.check_reuse(records, "generated")

    def test_history_requires_an_observable_change(self):
        verify = load("verify")
        prefix = verify.version_prefix(b"a\0")
        upper = prefix[:-1] + b"\1"
        both = (1, b"a\0", prefix + b"\0" * 8, upper, b"")
        changed = (1, b"a\0", prefix, upper, b"")
        with self.assertRaisesRegex(ValueError, "no prefix-only"):
            verify.history_witnesses([both])
        self.assertEqual(verify.history_witnesses([both, changed]), 1)

    def test_decoder_rejects_oversized_canonical_lower_bound(self):
        verify = load("verify")
        prefix = verify.version_prefix(b"a" * 65517)
        self.assertFalse(verify.exact_prefix(prefix, prefix[:-1] + b"\1", "canonical"))

    def test_zero_placement_is_the_only_difference_in_decode_profiles(self):
        bench = load("bench")
        for size in (8, 12, 32, 112):
            for offset in range(size):
                original = bytes(range(1, size + 1))
                sparse = bench.place_zeros(original, offset, "sparse")
                clustered = bench.place_zeros(original, offset, "clustered")
                for key in (sparse, clustered):
                    self.assertEqual(len(key), size)
                    self.assertEqual(key.count(0), 3)
                    self.assertNotEqual(key[0], 0)
                self.assertEqual(sparse.replace(b"\0", b""), clustered.replace(b"\0", b""))
                self.assertNotIn(b"\0\0", sparse)
                self.assertIn(b"\0\0\0", clustered)

    def test_current_and_prior_goany_sources_do_not_share_a_module(self):
        runner = load("runner")
        with TemporaryDirectory() as directory:
            root = Path(directory)
            candidates = []
            for name in ("current", "prior"):
                source = root / f"{name}.rs"
                source.write_bytes(b"// " + name.encode())
                candidates.append(runner.stage_rust_client(root, name, source, "goany"))
            for name, client in zip(("current", "prior"), candidates, strict=True):
                self.assertEqual((client / "generated.rs").read_bytes(), b"// " + name.encode())
                self.assertEqual((client / "codec.rs").read_bytes(),
                                 (DRIVERS / "generated_adapter.rs").read_bytes())
            old = runner.stage_rust_client(root, "old", root / "prior.rs", "experiment")
            self.assertEqual((old / "codec.rs").read_bytes(), b"// prior")
            self.assertFalse((old / "generated.rs").exists())

    def test_unexpected_allocation_reports_seed_and_bytes(self):
        bench = load("bench")
        records = {mode: {"allocation_calls": 0, "allocated_bytes": 0} for mode in bench.MODES}
        records["prefix_range"].update(allocation_calls=1, allocated_bytes=16)
        with self.assertRaisesRegex(ValueError, "go.*prefix_range.*1 call.*16 bytes.*seed 123"):
            bench.check_reuse(records, "go", 123)

    def test_reused_buffer_bytes_cannot_be_hidden_by_zero_calls(self):
        bench = load("bench")
        records = {mode: {"allocation_calls": 0, "allocated_bytes": 0} for mode in bench.MODES}
        records["stage_32"]["allocated_bytes"] = 8
        with self.assertRaisesRegex(ValueError, "stage_32"):
            bench.check_reuse(records, "generated")

    def test_change_experiment_must_exercise_the_emitter(self):
        runner = load("runner")
        before = dict(go="func A()", hand="fn a()", generated="fn A()")
        changed = before | {"go": "// comment\nfunc A()"}
        with self.assertRaisesRegex(ValueError, "identical generated Rust"):
            runner.compatible_delta(before, changed)
        changed["generated"] = "fn A() { f(); }"
        stats = runner.compatible_delta(before, changed)
        self.assertEqual(stats["generated"], {"added": 1, "removed": 1})
        self.assertEqual(stats["manual_generated_edits"], 0)

    def test_host_replay_checks_work_before_ratios(self):
        runner = load("runner")
        record = dict(checksum_fnv1a64="ac", live_sink="d", operations=32,
                      output_bytes=120, p99_samples=8192, elapsed_ns=400)
        def signature():
            phase = {"go": {"stage_32": record.copy()}}
            return runner.work_signature({"seed": 2, "input": {"keys": 2},
                                          "timing_order": ["go"], "allocation_order": ["go"],
                                          "timing": phase, "alloc": phase})
        original = signature()
        record["elapsed_ns"] += 20
        self.assertEqual(original, signature())
        for key in ("checksum_fnv1a64", "operations", "live_sink", "output_bytes", "p99_samples"):
            with self.subTest(key=key):
                old = record[key]
                record[key] = 0
                self.assertNotEqual(original, signature())
                record[key] = old

    def test_replay_rejects_host_or_binary_substitution(self):
        runner = load("runner")
        with TemporaryDirectory() as directory:
            root = Path(directory)
            binaries = {name: root / name for name in runner.BENCH_NAMES}
            for path in binaries.values():
                path.write_bytes(path.name.encode())
            evidence = {"host": "first", "binaries_sha256": {
                name: runner.sha256(path) for name, path in binaries.items()}}
            with self.assertRaisesRegex(ValueError, "different host"):
                runner.check_bundle(root, evidence, "first")
            self.assertEqual(runner.check_bundle(root, evidence, "second"), binaries)
            binaries["hand_alloc"].write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "hand_alloc"):
                runner.check_bundle(root, evidence, "second")
            evidence["binaries_sha256"].pop("go")
            with self.assertRaisesRegex(ValueError, "binary set"):
                runner.check_bundle(root, evidence, "second")
