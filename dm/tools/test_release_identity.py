"""Check that a source tree asks players for one consistent game build."""

import re
import sys
import tempfile
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import install

ROOT = Path(__file__).resolve().parents[2]
SWIFT = ROOT / "dm/launcher/Sources"


class ReleaseIdentity(unittest.TestCase):
    def test_build_and_files(self):
        product = (ROOT / "dm/PRODUCT").read_text().strip()
        self.assertRegex(product, rf"^{re.escape(install.VERSION)}-r[1-9][0-9]*$")
        path = f"data/switch/{install.VERSION}/Update"
        setup = (ROOT / "setup.sh").read_text()
        self.assertIn(f"GAME=$DM_ROOT/{path};", setup)
        sums = setup.split("done <<SUMS\n", 1)[1].split("\nSUMS", 1)[0]
        self.assertCountEqual(
            sums.splitlines(),
            [f"{sha} {name}" for name, sha in install.EXEFS_SHA.items()],
        )
        self.assertIn(
            f"$(DM_ROOT)/{path}/RomFS)", (ROOT / "dm/host/Makefile").read_text()
        )
        self.assertIn(f'"{path}"', (SWIFT / "LauncherCore/Packs.swift").read_text())
        check = (SWIFT / "LauncherCore/GameFileCheck.swift").read_text()
        self.assertIn(f'"{path}"', check)
        self.assertIn(f'mainSHA256 = "{install.EXEFS_SHA["main"]}"', check)

    def test_player_instructions(self):
        # Exercise the actual rejection message with a bogus file. Older updates
        # may appear in launcher warnings, so check the positive prompt separately.
        with tempfile.TemporaryDirectory() as folder:
            exe = Path(folder) / "ExeFS"
            exe.mkdir()
            for name in install.EXEFS_SHA:
                (exe / name).write_bytes(b"wrong build")
            reason = install.game_ok(types.SimpleNamespace(game=folder)) or ""
        versions = re.findall(r"not from version (1\.0\.[0-9]+\.0) ", reason)
        self.assertEqual(len(versions), 1, reason)
        update = versions[0]
        self.assertIn(
            f'requiredUpdate = "{update}"',
            (SWIFT / "LauncherCore/GameFileCheck.swift").read_text(),
        )
        self.assertIn(f"({install.VERSION})", reason)
        self.assertIn(
            f'Update {update}"', (SWIFT / "D2RMetalLauncher/Views.swift").read_text()
        )
        self.assertIn(
            f"not from version {update} ",
            (SWIFT / "D2RMetalLauncher/LauncherModel.swift").read_text(),
        )
        self.assertIn(
            f"Version {update}, extracted",
            (SWIFT / "LauncherCore/GameFileCheck.swift").read_text(),
        )
        for name in (
            "README.md",
            "docs/GAME_FILES.md",
            "docs/LAUNCHER.md",
            "docs/MAC.md",
            "docs/DEVELOPMENT.md",
        ):
            with self.subTest(guide=name):
                guide = (ROOT / name).read_text()
                if name != "docs/MAC.md":
                    self.assertEqual(
                        set(re.findall(r"\b1\.0\.[0-9]+\.0\b", guide)), {update}
                    )
                if name != "docs/LAUNCHER.md":
                    self.assertIn(f"data/switch/{install.VERSION}/Update", guide)


if __name__ == "__main__":
    unittest.main()
