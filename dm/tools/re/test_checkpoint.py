"""Test private snapshot integrity and workspace boundaries using only temporary synthetic files."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

import checkpoint

HERE = Path(__file__).resolve().parent


class SnapshotTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="workspace with spaces ")
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.workspace = self.base / "re"
        for name in ("notes/sub", "export", "log", "in", "live", "venv"):
            (self.workspace / name).mkdir(parents=True)
        for name in (
            "notes/sub/file.md",
            "export/profile.json",
            "names.tsv",
            "log/seed_names.tsv",
            "in/example.elf",
            "live/trace",
            "venv/python",
            "log/other",
        ):
            (self.workspace / name).write_text(name)

    def save(self):
        return checkpoint.save(self.workspace, lambda path: path.write_bytes(b"packed"))

    def test_retention_and_contents(self):
        first = self.save()
        (self.workspace / "names.tsv").write_text("new")
        self.save()
        third = self.save()
        manifest = checkpoint.verify(first)
        self.assertEqual(
            set(manifest["sha256"]),
            {
                "main.gzf",
                "names.tsv",
                "notes/sub/file.md",
                "export/profile.json",
                "log/seed_names.tsv",
            },
        )
        self.assertEqual((first / "names.tsv").read_text(), "names.tsv")
        self.assertEqual((third / "names.tsv").read_text(), "new")
        self.assertEqual(len(list(first.parent.iterdir())), 3)

    def test_tampering_and_missing_files(self):
        snap = self.save()
        for name in ("main.gzf", "names.tsv", "export/profile.json", "notes/sub/file.md"):
            with self.subTest(name=name):
                file = snap / name
                original = file.read_bytes()
                file.write_text("changed")
                with self.assertRaises(ValueError):
                    checkpoint.verify(snap)
                file.unlink()
                with self.assertRaises(ValueError):
                    checkpoint.verify(snap)
                file.write_bytes(original)
        (snap / "notes/extra.md").write_text("unexpected")
        with self.assertRaises(ValueError):
            checkpoint.verify(snap)

    def test_failed_pack_never_published(self):
        first = self.save()

        def broken(target):
            target.write_bytes(b"partial")
            raise OSError("interrupted")

        with self.assertRaises(OSError):
            checkpoint.save(self.workspace, broken)
        with self.assertRaises(ValueError):
            checkpoint.save(self.workspace, lambda path: path.touch())
        self.assertEqual(list(first.parent.iterdir()), [first])
        checkpoint.verify(first)

    def test_links_refused(self):
        (self.workspace / "notes/link").symlink_to(self.workspace / "in")
        with self.assertRaises(ValueError):
            self.save()

    def run_script(self, command, root):
        return subprocess.run(
            ["bash", str(HERE / "re.sh"), command],
            env={**os.environ, "DM_ROOT": str(root)},
            capture_output=True,
            text=True,
            check=False,
            timeout=20,
        )

    def test_workspace_protection(self):
        for root in (HERE, "relative"):
            run = self.run_script("setup", root)
            self.assertNotEqual(run.returncode, 0)
            self.assertIn("DM_ROOT", run.stderr)

    def test_absent_project_is_unavailable(self):
        install = self.base / "app/Ghidra"
        install.mkdir(parents=True)
        props = install / "application.properties"
        props.write_text("application.version=12.2\n")
        env = {**os.environ, "DM_ROOT": str(self.base), "GHIDRA_INSTALL_DIR": str(install.parent)}
        for command in ("snap", "export", "check"):
            result = subprocess.run(
                ["bash", str(HERE / "re.sh"), command], env=env, check=False, capture_output=True, timeout=10
            )
            self.assertEqual(result.returncode, 3, result.stderr)
        self.assertFalse((self.workspace / "ghidra").exists())

    def test_fresh_status_is_read_only(self):
        root = self.base / "missing"
        run = self.run_script("status", root)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("database absent", run.stdout)
        self.assertFalse(root.exists())


if __name__ == "__main__":
    unittest.main()
