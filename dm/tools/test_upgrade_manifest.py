"""Exercise the game-data and launcher transition on synthetic release feeds."""

import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from upgrade_manifest import check_upgrade_manifest, minimum_launcher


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


if __name__ == "__main__":
    unittest.main()
