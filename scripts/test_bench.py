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
