"""CI check for stale qualification reports. Timing thresholds stay out of CI."""
import json
from pathlib import Path
from statistics import median
import unittest


class ReportTest(unittest.TestCase):
    def test_published_results(self):
        root = Path(__file__).resolve().parent.parent
        manifests, reports = root / "manifests", root / "reports"
        revisions = dict(line.split() for line in (manifests / "revisions.txt").read_text().splitlines())
        pins = dict(treedb=revisions["tree-db/treedb"],
                    goany=(manifests / "measured.txt").read_text().strip(),
                    previous=(manifests / "previous.txt").read_text().strip())
        data = json.loads((reports / "measurements.json").read_text())
        self.assertEqual(data["pins"], pins)
        for name, sha in pins.items():
            if name != "previous":
                self.assertIn(f"{name} {sha}", (reports / "native.md").read_text().splitlines())
            self.assertIn(f"`{sha[:12]}`", (reports / "performance.md").read_text())

        libraries = {"id", "ptr", "both"}
        self.assertEqual(set(data["workloads"]), libraries | {"dot", "dot8", "escape"})
        for name, work in data["workloads"].items():
            with self.subTest(workload=name):
                clients = {"go", "cpp", "rust"} if name in libraries else {"go", "cpp", "cpp-refs", "js"}
                if name == "escape":
                    clients.update(("old", "old-refs"))
                elif name.startswith("dot"):
                    clients.update(("rust", "rust-refs", "rust-refs-noslp"))
                self.assertEqual(set(work["summary"]), clients)
                samples = work["samples"]
                self.assertEqual(len(samples), 9)
                for field in ("seed", "checksum"):
                    self.assertEqual(len({s[field] for s in samples}), 9)
                for s in samples:
                    self.assertEqual(set(s["ns"]), clients)
                    self.assertGreater(min(s["ns"].values()), 0)
                for client in clients:
                    costs = [s["ns"][client] / work["rows"] for s in samples]
                    ratios = [s["ns"][client] / s["ns"]["go"] for s in samples]
                    expected = (min(costs), median(costs), max(costs), median(ratios))
                    self.assertEqual(work["summary"][client], [round(x, 4) for x in expected])


if __name__ == "__main__":
    unittest.main()
