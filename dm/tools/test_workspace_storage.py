"""Check the private storage report on synthetic workspaces without relying on APFS."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import workspace_storage as storage


class StorageTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_shared_blocks_hardlinks_and_run_grouping(self):
        area = self.root / "versions/candidate/run/scene"
        area.mkdir(parents=True)
        src = area / "first"
        src.write_bytes(os.urandom(8192))
        os.link(src, area / "second")
        (area / "cycle").symlink_to(self.root)
        allocated = src.stat().st_blocks * 512
        self.assertGreater(allocated, 0)
        result = storage.scan(self.root, lambda _: 0)
        self.assertEqual(result["errors"], 0)
        self.assertEqual(result["groups"], [{"area": "versions/candidate/run/scene",
                                              "allocated": allocated, "exclusive": 0, "unknown": 0}])

    def test_missing_or_invalid_private_size_is_unknown(self):
        f = self.root / "file"
        f.write_bytes(os.urandom(8192))
        allocated = f.stat().st_blocks * 512
        for size in (None, allocated + 1, -1):
            with self.subTest(size=size):
                row = storage.scan(self.root, lambda _, value=size: value)["groups"][0]
                self.assertEqual(row["unknown"], allocated)
                self.assertEqual(row["exclusive"], 0)
        row = storage.scan(self.root, lambda _: allocated)["groups"][0]
        self.assertEqual(row["exclusive"], allocated)

    def test_multiple_exposed_apps_exclude_retired_and_nested_helpers(self):
        for folder in ("a", "b", "archive.noindex"):
            (self.root / folder / "QA.app/Contents/Helper.app").mkdir(parents=True)
        (self.root / "QA.app.noindex").mkdir()
        self.assertEqual(storage.scan(self.root)["apps_outside_noindex"], {"QA.app": 2})
        self.assertEqual(storage.scan(self.root / "archive.noindex")["apps_outside_noindex"], {})

    def test_symlink_root_refused(self):
        link = self.root / "link"
        link.symlink_to(self.root)
        with self.assertRaises(ValueError):
            storage.scan(link)

    @mock.patch.object(storage.shutil, "disk_usage")
    def test_preflight_destination_and_reserve(self, usage):
        usage.return_value.free = storage.RESERVE + 1024
        out = self.root / "future" / "build"
        storage.preflight(out, 1024)
        usage.assert_called_once_with(self.root.resolve())
        with self.assertRaisesRegex(ValueError, "reserve"):
            storage.preflight(out, 1025)
        with self.assertRaises(ValueError):
            storage.preflight(out, 0)
        self.assertFalse(out.exists())

    @mock.patch.object(storage, "preflight")
    def test_raw_recording_bytes_and_destination(self, check):
        storage.check_recording({}, self.root)
        check.assert_not_called()
        env = {"DM_FRAME_REC": "1:5:run/edge", "DM_GAME_RES": "2560x1440", "DM_FPS": "60"}
        storage.check_recording(env, self.root)
        check.assert_called_with(self.root / "run", 2560 * 1440 * 4 * 301)
        storage.check_recording({"DM_FRAME_REC": f"1:0.5:{self.root}/clip:10,20,100,80"}, "/")
        check.assert_called_with(self.root, 100 * 80 * 4 * 61)
        for spec in ("1:inf:a", "2:-1:out", "0:1:a:1,2,0,5", "0:5:"):
            with self.assertRaises(ValueError):
                storage.check_recording({"DM_FRAME_REC": spec}, self.root)

    @mock.patch.object(storage, "preflight")
    def test_rehearsal_resume_preserves_evidence(self, check):
        check.side_effect = ValueError("no space")
        with self.assertRaises(ValueError):
            storage.rehearsal(self.root, "one")
        self.assertFalse((self.root / "run").exists())
        check.side_effect = None
        paths = storage.rehearsal(self.root, "one")
        self.assertEqual(list(paths.values()), ["empty", "empty"])
        clean, upgrade = map(Path, paths)
        self.assertTrue(clean.parent.name.endswith(".noindex"))
        (clean / "evidence").write_text("preserved")
        self.assertEqual(storage.rehearsal(self.root, "one"), {str(clean): "populated", str(upgrade): "empty"})
        self.assertEqual((clean / "evidence").read_text(), "preserved")
        upgrade.rmdir()
        upgrade.symlink_to(self.root)
        for name in ("one", "../escape", ""):
            with self.assertRaises(ValueError):
                storage.rehearsal(self.root, name)


if __name__ == "__main__":
    unittest.main()
