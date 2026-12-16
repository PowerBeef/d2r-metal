"""Synthetic build comparisons and consistency of the version checks shipped by each installer."""

import hashlib
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import check_update
import install


class UpdateCheck(unittest.TestCase):
    def test_inspection_refuses_occupied_or_linked_staging_paths(self):
        # Exercise only the preflight. No importer, credentials or packages are needed.
        script = Path(__file__).with_name("extract_game.sh")
        for subpath in ("Update", "Update.part", "linked-update", "linked-parent"):
            with self.subTest(subpath=subpath), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                candidate = root / "re/candidate"
                candidate.parent.mkdir()
                if subpath == "linked-parent":
                    candidate.symlink_to(root / "missing", target_is_directory=True)
                elif subpath == "linked-update":
                    candidate.mkdir()
                    (candidate / "Update").symlink_to(root / "missing", target_is_directory=True)
                else:
                    (candidate / subpath).mkdir(parents=True)
                    (candidate / subpath / "sentinel").touch()
                before = set(root.rglob("*"))
                result = subprocess.run(
                    ["bash", str(script), "--inspect", "unused", "unused"],
                    env={"DM_ROOT": tmp, "PATH": "/usr/bin:/bin"},
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(result.returncode, 1)
                self.assertIn("Candidate path already in use", result.stderr)
                self.assertEqual(set(root.rglob("*")), before)

    def test_installer_contract(self):
        repo = Path(__file__).resolve().parents[2]
        for script in ("setup.sh", "dm/tools/extract_game.sh"):
            rows = re.findall(r"^([a-f0-9]{64}) (main|sdk|subsdk0)$", (repo / script).read_text(), re.MULTILINE)
            self.assertEqual({name: digest for digest, name in rows}, install.EXEFS_SHA, script)
        swift = (repo / "dm/launcher/Sources/LauncherCore/GameFileCheck.swift").read_text()
        self.assertIn(install.EXEFS_SHA["main"], swift)
        self.assertTrue((repo / "dm/PRODUCT").read_text().startswith(install.VERSION + "-r"))

    def test_candidate_is_read_only_and_independent(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(install, "EXEFS_SHA", {"main": hashlib.sha256(b"original").hexdigest()}),
            patch.object(install, "ROMFS_SIZES", {"a.data": 3}),
        ):
            parent = Path(tmp)
            root = parent / "Update"
            exe = root / "ExeFS"
            data = root / "RomFS/data"
            exe.mkdir(parents=True)
            data.mkdir(parents=True)
            self.assertEqual(check_update.compare(root)["verdict"], "INCOMPLETE")
            (exe / "main").write_bytes(b"original")
            (data / "build_manifest.psv").write_bytes(b"manifest")
            (data / "a.data").write_bytes(b"123")
            self.assertEqual(check_update.compare(parent)["verdict"], "MATCH")
            (exe / "main").write_bytes(b"candidate")
            self.assertEqual(check_update.compare(root)["verdict"], "DIFFERENT")
            (data / "a.data").write_bytes(b"changed")
            (data / "b.data").write_bytes(b"other")
            result = check_update.compare(parent)
            self.assertFalse(result["modules"]["main"]["matches"])
            self.assertEqual(result["changed_sizes"]["a.data"], {"expected": 3, "observed": 7})
            self.assertEqual(result["additional_archives"], ["b.data"])
            self.assertEqual((exe / "main").read_bytes(), b"candidate")
            self.assertEqual(check_update.compare(parent / "missing")["verdict"], "INCOMPLETE")


if __name__ == "__main__":
    unittest.main()
