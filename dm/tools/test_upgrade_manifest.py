"""Exercise the game-data and launcher transition on synthetic release feeds."""

import copy
import hashlib
import io
import json
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from upgrade_manifest import (
    check_runtime_archive,
    check_runtime_identity,
    check_upgrade_manifest,
    minimum_launcher,
)


def release(version, build, product, minimum):
    return {
        "version": version,
        "build": build,
        "product": product,
        "launcher": {"build": build, "version": version, "min_build": minimum},
        "runtime": {"version": version},
    }


class UpgradeManifest(unittest.TestCase):
    def setUp(self):
        self.previous = release("2.1.0", 860, "3.3.94012-r54", 0)
        self.new = release("2.2.0-qa", 867, "3.4.95035-r55", 867)

    def test_migrate_then_update_launcher_only(self):
        before = copy.deepcopy((self.previous, self.new))
        self.assertEqual(minimum_launcher(self.previous, self.new["product"], 867), 867)
        check_upgrade_manifest(self.previous, self.new)
        patch = release("2.2.1", 868, self.new["product"], 867)
        check_upgrade_manifest(self.new, patch)
        self.assertEqual((self.previous, self.new), before)
        patch["launcher"]["min_build"] = 0
        with self.assertRaises(ValueError):
            check_upgrade_manifest(self.new, patch)

    def test_same_game(self):
        for floor in (0, 860, 867):
            for product in ("3.3.94012-r54", "3.3.94012-r55"):
                check_upgrade_manifest(
                    self.previous, release("2.1.1", 867, product, floor)
                )

    def test_migration_cannot_skip_launcher(self):
        for floor in (-1, 0, 860, 866, 868, True, "867", 867.0, None):
            with self.subTest(floor=floor), self.assertRaises(ValueError):
                self.new["launcher"]["min_build"] = floor
                check_upgrade_manifest(self.previous, self.new)

    def test_product_must_advance(self):
        for product in (
            "3.3.94012-r53",
            "3.4.95035-r54",
            "3.2.99999-r56",
            "3.4.95035-r0",
            "3.4.95035-r55-touch",
            "3.4.95035",
            None,
        ):
            with self.subTest(product=product), self.assertRaises(ValueError):
                self.new["product"] = product
                check_upgrade_manifest(self.previous, self.new)

    def test_inconsistent_release(self):
        for key, values in {
            "build": (860, 859, True, 867.0, None),
            "launcher": (None, [], {}),
            "runtime": (None, []),
            "launcher.build": (866, True, "867", None),
            "launcher.version": ("2.1.0", None),
            "runtime.version": ("2.1.0", None),
        }.items():
            for value in values:
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    candidate = copy.deepcopy(self.new)
                    path = key.split(".")
                    parent = candidate if len(path) == 1 else candidate[path[0]]
                    parent[path[-1]] = value
                    check_upgrade_manifest(self.previous, candidate)

    def test_versioned_pack_folder(self):
        for name in ("", "2.1.0", "2.1.0/other", "2.2.0\n", None):
            with self.subTest(name=name), self.assertRaises(ValueError):
                check_upgrade_manifest(
                    self.previous, release(name, 867, self.new["product"], 867)
                )

    def test_missing_reference(self):
        for bad in (
            None,
            [],
            {},
            {"build": 860},
            release("2.1.0", 860, self.new["product"], 861),
        ):
            with self.assertRaises(ValueError):
                check_upgrade_manifest(bad, self.new)
            with self.assertRaises(ValueError):
                check_upgrade_manifest(self.previous, bad)


class RuntimeIdentity(unittest.TestCase):
    def setUp(self):
        self.feed = release("2.2.0-qa", 867, "3.4.95035-r55", 867)
        self.feed.update(schema=1, commit="abc1234", macos_min="27.0", chain="qa")
        self.feed["runtime"].update(name="runtime.tar.gz")
        self.feed["tools"] = {"version": "4", "name": "tools.tar.gz"}
        self.inner = copy.deepcopy(self.feed)
        del self.inner["launcher"]
        for section in ("tools", "runtime"):
            self.inner[section].update(size=0, sha256="0")

    def test_adhoc_and_signed_feeds(self):
        for team in (None, "TESTTEAM"):
            if team:
                self.feed["team_id"] = self.inner["team_id"] = team
            before = copy.deepcopy((self.feed, self.inner))
            check_runtime_identity(self.feed, self.inner)
            self.assertEqual(before, (self.feed, self.inner))

    def test_archive_identity(self):
        for key in (
            "build",
            "schema",
            "commit",
            "version",
            "macos_min",
            "product",
            "chain",
            "team_id",
            "runtime.name",
            "runtime.version",
            "tools.version",
            "tools.name",
        ):
            for value in (None, True, "wrong", " "):
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    inner = copy.deepcopy(self.inner)
                    section, _, field = key.rpartition(".")
                    target = inner[section] if section else inner
                    target[field] = value
                    check_runtime_identity(self.feed, inner)
        self.feed["build"] = self.inner["build"] = 1
        self.inner["build"] = True
        with self.assertRaises(ValueError):
            check_runtime_identity(self.feed, self.inner)
        self.inner["build"] = 1
        self.feed["runtime"]["version"] = self.inner["runtime"]["version"] = "wrong"
        with self.assertRaises(ValueError):
            check_runtime_identity(self.feed, self.inner)

    def test_final_archive(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        archive = Path(folder.name) / "runtime.tar.gz"

        def pack(*names):
            data = json.dumps(self.inner).encode()
            with tarfile.open(archive, "w:gz") as tar:
                for name in names:
                    member = tarfile.TarInfo(name)
                    member.size = len(data)
                    tar.addfile(member, io.BytesIO(data))
            self.feed["runtime"].update(
                size=archive.stat().st_size,
                sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
            )

        pack("./manifest.json")
        check_runtime_archive(self.feed, archive)
        self.feed["runtime"]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "checksum"):
            check_runtime_archive(self.feed, archive)
        for names in (
            ("nested/manifest.json",),
            ("manifest.json", "./manifest.json"),
            ("./manifest.json", "./Manifest.json"),
        ):
            pack(*names)
            with self.assertRaisesRegex(ValueError, "one regular"):
                check_runtime_archive(self.feed, archive)
        self.inner["commit"] = "stale"
        pack("manifest.json")
        with self.assertRaisesRegex(ValueError, "commit"):
            check_runtime_archive(self.feed, archive)


if __name__ == "__main__":
    unittest.main()
