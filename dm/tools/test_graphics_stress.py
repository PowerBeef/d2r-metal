"""Synthetic graphics and thermal evidence checks. Never launches an app."""

import json
import tempfile
import unittest
from pathlib import Path

import graphics_stress as stress


class StressChecks(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.port = self.root / "port.log"

    def fixture(self, device=False):
        result = {
            "backend": "device" if device else "mac-app",
            "name": "graphics_stress",
            "elapsed_s": 80,
            "bgrun": None if device else "0",
            "verdict": "OK",
            "disturbed": [],
        }
        (self.root / "result.json").write_text(json.dumps(result))
        events = [{"ev": "app", "state": "active", "emu": False}]
        states = [
            "[dm] EV " + json.dumps(e)
            for e in (
                {
                    "ev": "picture",
                    "how": "first",
                    "res": 3,
                    "up": 2,
                    "fg": 1,
                    "envsh": 1,
                    "shq": 1,
                    "envd": 1,
                    "rt": 1,
                    "osz": 1,
                },
                {"ev": "scale3d", "t": 1, "pct": 62, "tw": 1219, "th": 560, "ow": 1966, "oh": 904},
                {
                    "ev": "mfx",
                    "t": 2,
                    "who": "temporal",
                    "op": "build",
                    "iw": 1219,
                    "ih": 560,
                    "ow": 1966,
                    "oh": 904,
                },
                {
                    "ev": "rt_lighting",
                    "t": 3,
                    "level": 1,
                    "ao": 1,
                    "characters": 0,
                    "local": 0,
                    "reflections": 1,
                    "width": 1219,
                    "height": 560,
                },
            )
        ]
        jitter = "[dm] [nvn-mtl] temporal scaler: camera jitter seen (frame 1, 0.00 0.25 px)"
        if device:
            states.append(jitter)
            states.extend(["[dm] 温控档位 0（启动）", "[dm] 温控档位 0 → 1"])
            states.extend(
                f"[dm] [诊断] 第 {i} 秒 CPU 89% 帧率 59.9 GPU 22 ms 温控 1 "
                "亮度 0.5 电量 80% 充电中 低电量模式 关"
                for i in range(10, 81, 10)
            )
        else:
            host = self.root / "support/Logs/host.log"
            host.parent.mkdir(parents=True, exist_ok=True)
            host.write_text(jitter + "\n")
        shots, tsv = [], []
        for i, (area, load) in enumerate(stress.LOADS.items()):
            start = 500 * i + 1
            state = {
                "cmd": "state",
                "ok": True,
                "in_game": True,
                "hp": 1,
                "paused": False,
                "dead": False,
                "ev_dropped": 0,
                "area": load[0],
                "monsters": load[1],
                "lights_point": load[2],
                "lights_unit": load[3],
            }
            travel = ("travel_chaos", "travel_throne", "end")[i]
            for name, frame in [(area, start), (travel, start + 330)]:
                events.append({"ev": "mark", "name": name, "frame": frame})
                states.extend(
                    "[dm] RE " + json.dumps(d) for d in (state, {"cmd": "mark", "frame": frame, "ok": True})
                )
            for frame in range(start, start + 330):
                for gen in (1, 0):
                    ticket = frame * 2 - gen
                    shots.append(f"{ticket}\t{gen}\t0\t{ticket / 60:.6f}\t{frame}\n")
                for key, value in (("gpu_ms", 22), ("draws", 3000), ("frame_ms", 33.333)):
                    tsv.append(f"{frame}\t@{key}\t{value}\n")
        if device:
            states.extend("[dm] EV " + json.dumps(e) for e in events)
        else:
            (self.root / "events.ndjson").write_text("".join(json.dumps(e) + "\n" for e in events))
        self.port.write_text("\n".join(states) + "\n")
        (self.root / "pace.shown").write_text("".join(reversed(shots)))
        (self.root / "nvn.tsv").write_text("".join(tsv))

    def test_separate_windows_ignore_loading(self):
        for device in (True, False):
            self.fixture(device)
            result = stress.report(self.root)
            self.assertEqual(result["screen"], "within budget")
            self.assertEqual(list(result["windows"]), list(stress.LOADS))
            self.assertEqual(result["windows"]["chaos"]["timing"]["displayed_pairs"], 330)
            self.assertEqual(result["areas"]["chaos"]["discarded"], 0)
            self.assertEqual(result["graphics"]["rt_lighting"][0]["level"], 1)
            self.assertEqual(result["graphics"]["temporal"][0]["iw"], 1219)
            self.assertAlmostEqual(result["windows"]["throne"]["timing"]["displayed_real_fps"], 30, places=3)
            if device:
                self.assertEqual(result["thermal"]["peak"], 1)
                self.assertEqual(result["thermal"]["samples"], 8)
                self.assertTrue(result["thermal"]["initial_power"]["charging"])
                self.assertEqual(result["thermal"]["fair_samples"], 8)
                self.assertEqual(result["thermal"]["power_samples"], 8)
                self.assertEqual(result["thermal"]["brightness_min"], 0.5)

    def test_continuous_rounds_charge_the_boundary_once(self):
        # A 100 ms pause appears only between two rounds. Loading between
        # different areas must stay excluded, even when timestamps restart.
        scores, traces = {}, {}
        for area in stress.LOADS:
            rows = [(i, 1 - i % 2, 1 + i / 60 + (0.1 if i >= 60 else 0)) for i in range(120)]
            traces[area] = rows
            for n, window in enumerate((rows[:60], rows[60:])):
                scores[f"{area}_{n}"] = {
                    "area": area,
                    "timing": stress.shown.summarize(window),
                    "gpu_ms": {"p95": 20},
                    "issues": [],
                }
        result = stress.area_trends(scores, traces, 60)
        self.assertEqual(result["den"]["late"], 1)
        self.assertEqual(result["chaos"]["continuous"]["max_ms"], 116.667)
        self.assertIn("uneven pacing", result["throne"]["issues"])
        traces["den"].pop(60)
        with self.assertRaisesRegex(ValueError, "ticket"):
            stress.area_trends(scores, traces, 60)

    def test_power_outlier_in_middle_is_visible(self):
        self.fixture(True)
        original = self.port.read_text()
        for replacement in ("亮度 0.1", "unavailable"):
            with self.subTest(replacement=replacement):
                prefix = "第 40 秒 CPU 89% 帧率 59.9 GPU 22 ms 温控 1 "
                self.port.write_text(original.replace(prefix + "亮度 0.5", prefix + replacement))
                result = stress.report(self.root)
                self.assertEqual(result["screen"], "review")
                self.assertEqual(result["thermal"]["initial_power"], result["thermal"]["final_power"])
        self.port.write_text(original.replace("亮度 0.5", "亮度 1.2", 1))
        with self.assertRaisesRegex(ValueError, "brightness"):
            stress.report(self.root)

    def test_full_phone_disconnect_and_unknown_power_state(self):
        self.fixture(True)
        full = self.port.read_text().replace("充电中", "已充满")
        self.port.write_text(full)
        stable = stress.report(self.root)
        self.assertEqual(stable["screen"], "within budget")
        self.assertEqual(stable["thermal"]["battery_states"], ["full"])
        for changed in (
            full.replace("已充满", "未充电", 1),
            full.replace("已充满", "充电状态未知"),
            full.replace("低电量模式 关", "低电量模式 未知", 1),
            full.replace("低电量模式 关", "低电量模式 开", 1),
        ):
            self.port.write_text(changed)
            result = stress.report(self.root)
            self.assertEqual(result["thermal"]["charging_samples"], 0)
            self.assertEqual(result["screen"], "review")
            self.assertTrue(result["issues"])

    def test_interrupted_phone_log_is_diagnostic_only(self):
        self.fixture(True)
        with self.port.open("a") as stream:
            stream.write("[dm] thermal pressure 2, reducing live graphics cost\n[dm] 温控档位 2 → ")
        snapshot = stress.thermal_summary(self.port, partial=True)
        self.assertEqual(snapshot["peak"], 2)
        self.assertEqual(snapshot["last_sample_s"], 80)
        with self.assertRaises(ValueError):
            stress.report(self.root)

    def test_async_build_needs_actual_temporal_encoder(self):
        self.fixture()
        host = self.root / "support/Logs/host.log"
        host.write_text(host.read_text() + "temporal scaler: content outside range, using spatial\n")
        self.assertEqual(stress.report(self.root)["screen"], "review")
        host.write_text("temporal scaler: build only\n")
        with self.assertRaisesRegex(ValueError, "camera jitter"):
            stress.report(self.root)

    def test_simulated_display_requires_real_drawable_work(self):
        self.fixture()
        host = self.root / "support/Logs/host.log"
        screen = host.read_text() + "DM_TEST_SCREEN_PX: the main screen counts as 3840x2160 px\n"
        canvas = "DM_TEST_DRAWABLE_PX: the canvas is 3840x2160 px whatever the window's size\n"
        for extra in ("", canvas.replace("3840", "2560")):
            host.write_text(screen + extra)
            with self.assertRaisesRegex(ValueError, "drawable"):
                stress.report(self.root)
        host.write_text(screen + canvas)
        display = stress.report(self.root)["graphics"]["display_override_px"]
        self.assertEqual(display["screen"], [3840, 2160])
        self.assertEqual(display["drawable"], display["screen"])

    def test_demand_renderer_evidence(self):
        self.fixture()
        orig = self.port.read_text()
        self.port.write_text(orig.replace('"rt_lighting"', '"unrelated"'))
        self.assertEqual(stress.report(self.root)["screen"], "review")
        self.port.write_text(orig.replace('"temporal"', '"spatial"'))
        with self.assertRaisesRegex(ValueError, "temporal"):
            stress.report(self.root)
        self.port.write_text(orig.replace('"build"', '"fail"'))
        with self.assertRaisesRegex(ValueError, "MetalFX failed"):
            stress.report(self.root)

    def test_comparison_inputs_never_capture_private_values(self):
        env = {
            "DM_RT": "0",
            "DM_TEST_LOAD": "gpu:200",
            "DM_TEST_DRAWABLE_PX": "3840x2160",
            "DM_BRIGHTNESS": "0.40",
            "DM_SAVE": "/private",
            "DM_TEST_VIDEO_FIRSTBOOT": "1",
            "DM_AUDIO": "1",
            "OTHER": "private",
        }
        inputs = stress.graphics_inputs(env)
        self.assertEqual(inputs["overrides"], ["DM_RT", "DM_TEST_DRAWABLE_PX", "DM_TEST_LOAD"])
        self.assertTrue(inputs["brightness_override"])
        self.assertTrue(inputs["audio"] and inputs["first_boot"])
        self.assertNotIn("private", json.dumps(inputs))

    def test_invalid_state_or_telemetry(self):
        for needle, replacement in [
            ('"monsters": 80', '"monsters": 79'),
            ('"lights_unit": 48', '"lights_unit": 0'),
            ('"paused": false', '"paused": true'),
            ('"ev_dropped": 0', '"ev_dropped": 1'),
            ("温控档位 0 → 1", "温控档位 1 → 2"),
            ("温控 1", "unavailable"),
            ('"name": "chaos"', '"name": "den"'),
            ('"emu": false', '"emu": true'),
        ]:
            with self.subTest(value=needle):
                self.fixture(True)
                self.port.write_text(self.port.read_text().replace(needle, replacement))
                with self.assertRaises(ValueError):
                    stress.report(self.root)

    def test_missing_samples_fail_closed(self):
        for filename in ("nvn.tsv", "pace.shown"):
            self.fixture()
            f = self.root / filename
            f.write_text(f.read_text().split("\n", 1)[1])
            with self.assertRaises((ValueError, KeyError)):
                stress.report(self.root)

    def test_slow_run_is_not_a_pass(self):
        self.fixture()
        path = self.root / "nvn.tsv"
        path.write_text(
            path.read_text().replace("@gpu_ms\t22", "@gpu_ms\t32").replace("@draws\t3000", "@draws\t0", 1)
        )
        result = stress.report(self.root)
        self.assertEqual(result["screen"], "review")
        self.assertEqual(result["windows"]["den"]["zero_draw_frames"], 1)
        self.assertIn("low GPU headroom", result["windows"]["chaos"]["issues"])

    def test_thermal_monitor_partial_writes_and_timeout(self):
        monitor = stress.ThermalGuard()
        with self.assertRaises(ValueError):
            monitor.check(self.port, True, 0)
        self.port.write_text("[dm] 温控档位 0（启动）\n[dm] 温控档位 0 → ")
        monitor.check(self.port, True, 10)
        with self.assertRaisesRegex(ValueError, "stale"):
            monitor.check(self.port, True, 55)
        with self.port.open("a") as stream:
            stream.write("2\n[dm] 温控档位 2 → 1\n")
        with self.assertRaisesRegex(ValueError, "serious"):
            monitor.check(self.port, True, 56)

    def test_focus_loss_interrupts_measurement(self):
        self.port.write_text('[dm] EV {"ev":"app","state":"resign"}\n')
        with self.assertRaisesRegex(ValueError, "foreground"):
            stress.ThermalGuard().check(self.port, False, 0)

    def test_soak_rounds_remain_bounded(self):
        for rounds in (2, 40, 80):
            text = stress.soak(rounds)
            marks = [
                (line.split()[1], n) for n, line in enumerate(text.splitlines()) if line.startswith("mark ")
            ]
            self.assertEqual(len(stress.windows(marks, "graphics_soak")), 3 * rounds)
            self.assertEqual(sum(line.startswith("spawn ") for line in text.splitlines()), 5)
            self.assertEqual(text.count("goto "), 3)
            self.assertIn("save warlock", text)
            with self.assertRaises(ValueError):
                stress.windows(marks[:-1], "graphics_soak")
        for invalid in (1, 81):
            with self.assertRaises(ValueError):
                stress.soak(invalid)


if __name__ == "__main__":
    unittest.main()
