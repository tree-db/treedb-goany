import subprocess
import tempfile
import unittest
from pathlib import Path

from bench import checked, trials


class BenchmarkTest(unittest.TestCase):
    def test_wrong_missing_or_replayed(self):
        for bad in ((0, 5), (1, 0), (2, 3), (1, -1)):
            with self.assertRaises(ValueError):
                checked({"go": (1, 2), "cpp": bad}, set())
        with self.assertRaises(ValueError):
            checked({"go": (1, 2)}, {1})

    def test_rotating_paired_trials(self):
        order = []

        def runner(cwd, name, data):
            order.append(name)
            _, seed, rows = data.split()
            return seed + b" " + str(int(rows) * int(name)).encode()

        result = trials(runner, Path("."), "id", {"go": ["1"], "cpp": ["2"]}, 17, 3)
        self.assertEqual(order, list("12211221"))
        self.assertEqual(result["summary"]["cpp"], [2, 2, 2, 2])
        self.assertEqual(len(result["samples"]), 3)

    def test_dot_operands_change_on_every_revisit(self):
        # Instrument the actual driver instead of reimplementing its updates.
        template = (Path(__file__).parent / "perf/dot.go.txt").read_text()
        probe = template.replace('import "fixture.local/test/vectorops"', "").replace(
            "vectorops.DotFloat32Scalar", "observe"
        ) + """
var prevA, prevB [VECTOR_LENGTH]float32
var row int
func observe(a, b []float32) float32 {
    j := row % len(a)
    k := (row+1) % len(b)
    if row >= len(a) && (prevA[j] == a[j] || prevB[k] == b[k]) {
        panic("stationary dot operand")
    }
    prevA[j], prevB[k] = a[j], b[k]
    row++
    return 0
}
func main() {
    for trial := 0; trial <= 9; trial++ {
        row = 0
        workload((0x913db37 + trial*0x9e3779b1) & 0xffffffff, 10*VECTOR_LENGTH)
        if row != 10*VECTOR_LENGTH { panic("unexpected number of dot calls") }
    }
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "probe.go"
            for width in (8, 64):
                with self.subTest(width=width):
                    path.write_text(probe.replace("VECTOR_LENGTH", str(width)))
                    subprocess.run(["go", "run", path], check=True, cwd=tmp)
