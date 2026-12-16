import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from readonly import baseline


class ReadonlyBaselineTests(unittest.TestCase):
    def test_pinned_blobs_ignore_export_attributes(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, dst = Path(tmp) / "repo", Path(tmp) / "source"
            env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
            env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)

            def git(*args):
                return subprocess.check_output(["git", *args], cwd=repo, env=env, text=True)

            repo.mkdir()
            git("init", "-q")
            (repo / "source.go").write_bytes(b"package test\n")
            (repo / "note").write_bytes(b"$Format:%H$")
            git("add", "source.go", "note")
            git("-c", "user.name=test", "-c", "user.email=test@example.org",
                "commit", "-qm", "fixture", "--no-gpg-sign")
            sha = git("rev-parse", "HEAD").strip()
            (repo / ".git/info/attributes").write_text("*.go export-ignore\nnote export-subst\n")
            (repo / "source.go").write_text("uncommitted")
            baseline.archive(repo, sha, dst)
            self.assertEqual((dst / "source.go").read_bytes(), b"package test\n")
            self.assertEqual((dst / "note").read_bytes(), b"$Format:%H$")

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
