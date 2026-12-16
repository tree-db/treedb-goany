from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent / "readonly"))
from impact import ROOT, report, stages
from probe import invoke


def fixture():
    def fn(features, calls, export=""):
        return dict(Features=dict.fromkeys(features, 1), Calls=calls, Package=ROOT, Export=export)
    return {"Packages": {ROOT: {"Group": "engine"}}, "Functions": {
        "start": fn(["loop"], ["helper", "tail"], "Start"),
        "helper": fn(["switch"], ["start"]),
        "tail": fn(["loop"], []),
        "dynamic": fn(["dynamic-call"], []),
        "external": fn(["loop"], ["fmt.Println"]),
    }}


class Coverage(unittest.TestCase):
    def test_overlap_recursion_and_boundaries(self):
        fail = {"status": "failed", "error": "unsupported record statement *ast.ForStmt"}
        r = report(fixture(), {"start": [{"emit": fail}]}, [])
        for name in ("start", "helper"):
            self.assertEqual(r["rows"][name]["blockers"], ["loops", "switch"])
        self.assertEqual(r["impact"]["loops"]["sole"], 1)
        self.assertEqual(r["impact"]["loops"]["sole_reachable"], 1)
        self.assertEqual(r["impact"]["loops"]["diagnostic"], 1)
        self.assertEqual(r["impact"]["loops"]["sole_export"], 0)
        self.assertEqual(r["rows"]["dynamic"]["blockers"], ["boundary: dynamic dispatch"])
        self.assertEqual(r["rows"]["external"]["blockers"], ["boundary: dependency call", "loops"])
        self.assertFalse(r["rows"]["dynamic"]["reachable"])

    def test_stage_evidence(self):
        good, bad = {"status": "passed"}, {"status": "failed", "error": "unsupported"}
        self.assertEqual(stages([]), ("unprobed", "unprobed"))
        self.assertEqual(stages([{"emit": bad}]), ("failed", "unprobed"))
        failed = [{"emit": good, "compile": bad}]
        self.assertEqual(stages(failed), ("passed", "failed"))
        with self.assertRaises(ValueError):
            report(fixture(), {"start": failed}, ["start"])
        with self.assertRaises(ValueError):
            report(fixture(), {}, [])
        ok = [{"emit": good, "compile": good}]
        r = report(fixture(), {"start": ok}, [])
        self.assertEqual(r["rows"]["start"]["differential"], "unprobed")
        self.assertEqual(r["rows"]["helper"]["compile"], "unprobed")
        self.assertEqual(r["rows"]["start"]["blockers"], [])

    def test_stale_results_do_not_count(self):
        with tempfile.TemporaryDirectory() as tmp, patch("probe.subprocess.run") as run:
            path = Path(tmp) / "result"
            path.write_text("old")
            run.return_value.returncode = 0
            run.return_value.stderr = run.return_value.stdout = b""
            with self.assertRaises(ValueError):
                invoke(["compiler"], tmp, path)
            self.assertFalse(path.exists())
            run.return_value.returncode = 2
            run.return_value.stderr = b"panic: internal failure"
            with self.assertRaises(RuntimeError):
                invoke(["compiler"], tmp, path)
