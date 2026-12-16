import unittest
from pathlib import Path

from readonly import baseline


class ReadonlyBaselineTests(unittest.TestCase):
    def test_pins(self):
        raw = baseline.MANIFEST.read_text()
        pins = baseline.parse_pins(raw)
        self.assertEqual(pins[baseline.ENGINE], "b31ad87feee15486df440552b6cf60a43eb956c3")
        for bad in (raw[:-5], raw + raw, raw.replace("tree-db/", "other/"),
                    raw.replace(pins[baseline.ENGINE], "0" * 40)):
            with self.assertRaises(ValueError):
                baseline.parse_pins(bad)
        with self.assertRaises(ValueError):
            baseline.check_revision(pins[baseline.ENGINE], "a" * 40)

    def test_reject_lost_empty(self):
        rows = [{"key": "AA==", "found": True, "value": "", "external": False},
                {"key": "AQ==", "found": False, "value": None, "external": False}]
        baseline.validate_points(rows, mixed=False)
        rows[0]["value"] = None
        with self.assertRaises(ValueError):
            baseline.validate_points(rows, mixed=False)

    def test_exclusions(self):
        baseline.check_deps({"treedb.dev/readonly", "treedb.dev/engine/page"})
        for name in ("treedb.dev", "treedb.dev/engine/db", "net/http"):
            with self.assertRaises(ValueError):
                baseline.check_deps({"treedb.dev/readonly", name})

    def test_refuse_existing_directory(self):
        with self.assertRaises(FileExistsError):
            baseline.run(Path("."), Path("."), False)
