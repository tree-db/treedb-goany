import unittest

from qualify import inputs, verify, verify_dot_lengths


class QualificationTest(unittest.TestCase):
    def test_rejects_corrupt_missing_and_truncated_results(self):
        for actual in (b"", b"1\n", b"1\n3\n", b"1\n2\n3\n", b"1\n2"):
            with self.assertRaises(ValueError):
                verify("client", b"1\n2\n", actual)

    def test_dot_lengths(self):
        mirror = b"".join(f"{n}\n{128-n}\n0\n".encode() for n in range(129))
        with self.assertRaises(ValueError):
            verify_dot_lengths(mirror)
        equal = b"".join(f"{n}\n{n}\n0\n".encode() for n in range(129) if n != 64)
        verify_dot_lengths(mirror + equal)

    def test_vectors(self):
        rows = inputs().splitlines()
        self.assertEqual(len(set(rows[:256])), 256)
        self.assertEqual(len(set(rows[256:])), 1024)
        self.assertIn(b"4294967295", rows[:256])
        self.assertIn(b"8388607 255", rows[256:])
