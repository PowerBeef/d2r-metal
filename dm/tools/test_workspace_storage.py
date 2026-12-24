"""Check the private storage report on synthetic workspaces without relying on APFS."""

import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import workspace_storage as storage


class StorageTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def scenario(self, number, **fields):
        folder = self.root.resolve() / f"run/scenario/test_cli_20261223_110000_{number}"
        folder.mkdir(parents=True)
        (folder / "result.json").write_text(json.dumps({"verdict": "OK", **fields}))
        (folder / "screen.png").write_bytes(b"shot")
        return folder

    def test_retention_keeps_recent_runs_and_never_adopts_old_files(self):
        root = self.root.resolve()
        legacy = self.scenario(0)
        managed = [self.scenario(i) for i in range(1, 5)]
        start = time.time() - 60
        for i, run in enumerate(managed):
            storage.finish_run(root, run)
            os.utime(run / storage.MARKER, (start + i,) * 2)
        self.assertEqual(storage.expire_runs(legacy.parent, budget=12), 4)
        self.assertTrue((legacy / "screen.png").exists())
        self.assertTrue((managed[0] / "result.json").exists())
        self.assertFalse((managed[0] / "screen.png").exists())
        os.utime(managed[1] / storage.MARKER, (1, 1))
        storage.finish_run(root, self.scenario(10))
        self.assertFalse((managed[1] / "screen.png").exists())
        self.assertEqual(storage.expire_runs(legacy.parent, budget=0), 4)
        self.assertFalse((managed[2] / "screen.png").exists())
        self.assertTrue((managed[3] / "screen.png").exists())

    def test_pins_traces_edited_files_and_unjudged_runs_are_exempt(self):
        root = self.root.resolve()
        for i, fields in enumerate(({"failed": True}, {"verdict": "RED"}, {"disturbed": ["window"]})):
            folder = self.scenario(i, **fields)
            storage.finish_run(root, folder)
            self.assertFalse((folder / storage.MARKER).exists())
        pinned = self.scenario(4)
        storage.finish_run(root, pinned, keep=True)
        self.assertTrue((pinned / ".keep").exists())
        runs = [self.scenario(i) for i in range(5, 12)]
        for run in runs:
            storage.finish_run(root, run)
        (runs[0] / ".keep").touch()
        (runs[1] / "trace.gputrace").mkdir()
        (runs[2] / "screen.png").write_bytes(b"user edit")
        (runs[3] / storage.MARKER).write_text('{"../screen.png":[]}')
        (runs[4].parent / "latest").symlink_to(runs[4])
        self.assertEqual(storage.expire_runs(pinned.parent, budget=0), 0)
        self.assertTrue(all((run / "screen.png").exists() for run in runs))

    def test_benchmark_only_expires_generated_samples(self):
        root = self.root.resolve()
        for i in range(3):
            run = root / f"run/bench/route_20261223_11000{i}"
            rep = run / "r1"
            rep.mkdir(parents=True)
            (run / "bench.json").write_text('{"verdict":"OK"}')
            for name in ("nvn.tsv", "frames.tsv", "host.log", "steps.tsv", "events.ndjson"):
                (rep / name).write_text("x")
            (run / "r1.disturbed1").mkdir()
            (run / "r1.disturbed1/frames.tsv").write_text("disturbed")
            storage.finish_run(root, run)
            if not i:
                oldest = run
        os.utime(oldest / storage.MARKER, (1, 1))
        self.assertEqual(storage.expire_runs(run.parent), 2)
        self.assertEqual(sorted(p.name for p in (oldest / "r1").iterdir()), ["events.ndjson", "host.log", "steps.tsv"])
        self.assertTrue((oldest / "bench.json").exists())
        self.assertTrue((oldest / "r1.disturbed1/frames.tsv").exists())

    def test_only_one_new_mac_run_with_matching_config(self):
        root = self.root.resolve()
        run = root / "run/mac/20261223-100000-mac-enter-abcdef"
        (run / "result").mkdir(parents=True)
        (run / "result/result.json").write_text('{"verdict":"OK"}')
        (run / "result/game.png").write_bytes(b"screen")
        (run / "config.json").write_text('{"mode":"mac-enter"}')
        other = run.with_name(run.name + "2")
        other.mkdir()
        storage.finish_mac(root, "mac-enter", 0)
        self.assertFalse((run / storage.MARKER).exists())
        other.rmdir()
        storage.finish_mac(root, "mac-enter", 0)
        self.assertTrue((run / storage.MARKER).exists())

    @mock.patch.object(storage, "preflight")
    def test_unreviewed_previous_install_blocks_new_candidate(self, check):
        clean, _ = map(Path, storage.rehearsal(self.root, "old"))
        (clean / "build/cache").mkdir(parents=True)
        with self.assertRaisesRegex(ValueError, "previous rehearsal"):
            storage.rehearsal(self.root, "next")
        self.assertEqual(len(storage.rehearsal(self.root, "old")), 2)
        (clean / ".keep").touch()
        self.assertEqual(len(storage.rehearsal(self.root, "next")), 2)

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

    def test_count_d2r_inside_noindex_but_skip_parked_and_nested_apps(self):
        for path in ("one.noindex/D2R Metal.app/Contents/D2R Helper.app",
                     "two/D2R Metal Launcher.app", "D2R Metal.app.noindex"):
            (self.root / path).mkdir(parents=True)
        self.assertEqual(storage.scan(self.root)["d2r_apps"],
                         ["one.noindex/D2R Metal.app", "two/D2R Metal Launcher.app"])

    @mock.patch.object(storage.subprocess, "check_output", return_value="")
    @mock.patch.object(storage.subprocess, "run")
    def test_retained_selfupdate_parks_all_three_launchers(self, command, processes):
        run = self.root.resolve() / "run/launcher_selfupdate/20261210_010101"
        for folder in ("Apps.noindex", "ref.noindex", "root/build/launcher-previous.noindex"):
            (run / folder / "D2R Metal Launcher.app").mkdir(parents=True)
        processes.side_effect = ["", "path: /Applications/Other.app (0x1)"]
        command.return_value.returncode = 1
        storage.finish_launcher_run(run, "register", True)
        self.assertEqual(command.call_count, 3)
        self.assertEqual(len(list(run.rglob("*.app.noindex"))), 3)
        self.assertFalse(list(run.rglob("*.app")))

    @mock.patch.object(storage.subprocess, "check_output", return_value="")
    @mock.patch.object(storage.subprocess, "run")
    def test_update_cleanup_refuses_redirect_collision_and_running_game(self, command, processes):
        run = self.root.resolve() / "run/launcher_update/20261210_010101"
        app = run / "root/Game.noindex/D2R Metal.app"
        app.mkdir(parents=True)
        previous = run / "root/build/previous.noindex"
        previous.parent.mkdir()
        previous.symlink_to(self.root)
        with self.assertRaises(ValueError):
            storage.finish_launcher_run(run, "register", True)
        previous.unlink()
        parked = app.with_suffix(".app.noindex")
        parked.mkdir()
        with self.assertRaises(ValueError):
            storage.finish_launcher_run(run, "register", True)
        parked.rmdir()
        processes.return_value = str(app / "Contents/MacOS/game")
        with self.assertRaises(ValueError):
            storage.finish_launcher_run(run, "register", False)
        command.assert_not_called()
        self.assertTrue(app.exists())
        processes.side_effect = ["", f"path: {app} (0x2)"]
        with self.assertRaisesRegex(ValueError, "registrations"):
            storage.finish_launcher_run(run, "register", False)
        self.assertFalse(run.exists())
        self.assertEqual(command.call_args.args[0], ["register", "-u", str(app)])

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
    def test_previous_archives_count_toward_scenario_budget(self, check):
        archive = self.scenario(1) / "edge.raw.zst"
        archive.write_bytes(b"saved")
        out = self.scenario(2)
        env = {"DM_FRAME_REC": "0:1:edge", "DM_GAME_RES": "1x1", "DM_FPS": "30"}
        with mock.patch.object(storage, "GIB", 25), self.assertRaisesRegex(ValueError, "5 GiB"):
            storage.check_recording(env, out)
        self.assertEqual(archive.read_bytes(), b"saved")

    @mock.patch.object(storage, "preflight")
    def test_recording_budget_is_independent_of_disk_reserve(self, check):
        env = {"DM_FRAME_REC": "0:30:edge"}
        with self.assertRaisesRegex(ValueError, "5 GiB"):
            storage.check_recording(env, self.root)
        check.assert_called_once()
        check.reset_mock()
        storage.check_recording(dict(env, DM_QA_LARGE_CAPTURE="1"), self.root)
        check.assert_called_once()

    def test_launcher_cleanup_refuses_trace_in_disposable_fixture(self):
        run = self.root.resolve() / "run/launcher_update/20261210_010101"
        trace = run / "root/logs/gpu.gputrace"
        trace.mkdir(parents=True)
        with self.assertRaisesRegex(ValueError, "Protected"):
            storage.finish_launcher_run(run, "unused", False)
        self.assertTrue(trace.exists())

    @mock.patch.object(storage, "preflight")
    def test_recording_compression_verifies_and_reopens(self, check):
        import motion_scan

        root = self.root.resolve()
        folder = root / "run" / "visual"
        folder.mkdir(parents=True)
        raw = folder / "edge.raw"
        data = bytes(range(256)) * 64
        raw.write_bytes(data)
        raw.with_suffix(".tsv").write_text("# w 64 h 64 format 70\nindex\tticket\tframe\tkind\ttarget_s\n0\t1\t1\treal\t0.1\n")
        result = folder / "result.json"
        result.write_text('{"verdict":"RED"}')
        with self.assertRaises(ValueError):
            storage.compress_recording(root, raw)
        result.write_text('{"verdict":"OK"}')
        trace = folder / "render.gputrace"
        trace.mkdir()
        with self.assertRaises(ValueError):
            storage.compress_recording(root, raw)
        trace.rmdir()
        with mock.patch.object(storage.os, "link", side_effect=FileExistsError):
            with self.assertRaises(FileExistsError):
                storage.compress_recording(root, raw)
        self.assertEqual(raw.read_bytes(), data)
        details = storage.compress_recording(root, raw)
        self.assertGreater(details["bytes_saved"], 0)
        self.assertFalse(raw.exists())
        prefix = str(folder / "edge")
        self.assertEqual(motion_scan.recording(prefix)[3].tobytes(), data)
        with self.assertRaisesRegex(ValueError, "exceeds"):
            motion_scan.frame_file(str(raw), 100)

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
        fixture = upgrade / "Game.noindex/D2R Metal.app"
        fixture.mkdir(parents=True)
        with self.assertRaisesRegex(ValueError, "Park inactive"):
            storage.rehearsal(self.root, "two")
        self.assertIn(str(upgrade), storage.rehearsal(self.root, "one"))
        fixture.rename(fixture.with_suffix(".app.noindex"))
        self.assertEqual(len(storage.rehearsal(self.root, "two")), 2)
        fixture.with_suffix(".app.noindex").rmdir()
        fixture.parent.rmdir()
        upgrade.rmdir()
        upgrade.symlink_to(self.root)
        for name in ("one", "../escape", ""):
            with self.assertRaises(ValueError):
                storage.rehearsal(self.root, name)


if __name__ == "__main__":
    unittest.main()
