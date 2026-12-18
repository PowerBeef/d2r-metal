"""Check the offline save comparison on disposable files only."""

import hashlib
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from upgrade_check import assert_preserved, snapshot


class UpgradeCheck(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "before"
        self.copy = self.root.with_name("after")
        (self.root / "Settings").mkdir(parents=True)
        self.files = {
            "offline/character.d2s": b"character",
            "offline/stash.d2i": b"stash" * 500_000,
            "Settings/Settings.json": b"{}",
            "offline/extra": b"",
        }
        for name, data in self.files.items():
            path = self.root / name
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(data)
        shutil.copytree(self.root, self.copy)

    def test_copy_with_new_timestamps(self):
        expected = {k: hashlib.sha256(v).hexdigest() for k, v in self.files.items()}
        self.assertEqual(snapshot(self.root), expected)
        os.utime(self.copy / "offline/stash.d2i", (1, 1))
        assert_preserved(expected, snapshot(self.copy))

    def test_missing_empty_and_wrong_paths(self):
        for name, data in self.files.items():
            if not data:
                continue
            with self.subTest(name=name):
                path = self.copy / name
                path.unlink()
                with self.assertRaises(ValueError):
                    snapshot(self.copy)
                path.touch()
                with self.assertRaises(ValueError):
                    snapshot(self.copy)
                path.write_bytes(data)
        (self.copy / "Settings/Settings.json").rename(self.copy / "Settings.json")
        with self.assertRaises(ValueError):
            snapshot(self.copy)
        with self.assertRaises(ValueError):
            assert_preserved({}, {})

    def test_edit_add_rename_remove(self):
        before = snapshot(self.root)
        extra = self.copy / "offline/extra"
        for change in (
            lambda: extra.write_bytes(b"new"),
            lambda: extra.rename(self.copy / "other"),
            lambda: (self.copy / "other").unlink(),
            lambda: (self.copy / "additional").touch(),
        ):
            change()
            with self.assertRaises(ValueError):
                assert_preserved(before, snapshot(self.copy))
        extra.touch()
        (self.copy / "additional").unlink()
        (self.copy / "offline/stash.d2i").write_bytes(b"other" * 500_000)
        with self.assertRaises(ValueError):
            assert_preserved(before, snapshot(self.copy))

    def test_reject_non_regular_entries_without_exposing_paths(self):
        target = self.copy / "private-name"
        for dest in (
            self.root,
            self.root / "offline/character.d2s",
            self.root / "missing",
        ):
            target.symlink_to(dest)
            with self.assertRaises(ValueError) as error:
                snapshot(self.copy)
            self.assertNotIn(target.name, str(error.exception))
            target.unlink()
        os.mkfifo(target)
        with self.assertRaises(ValueError):
            snapshot(self.copy)
        alias = self.root.with_name("alias")
        alias.symlink_to(self.root)
        for invalid in (
            alias,
            self.root / "missing",
            self.root / "Settings/Settings.json",
        ):
            with self.assertRaises(ValueError):
                snapshot(invalid)


if __name__ == "__main__":
    unittest.main()
