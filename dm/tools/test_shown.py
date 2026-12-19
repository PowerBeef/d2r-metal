"""Test actual display cadence independently of planned targets or callback arrival order."""

import json
import math
import tempfile
import unittest
from pathlib import Path

import shown


class Presentations(unittest.TestCase):
    def test_discarded_generation_is_not_displayed(self):
        rows = [
            (0, 1, 0.0),
            (1, 0, 2.0),
            (2, 1, 0.0),
            (3, 0, 2.033333),
            (4, 1, 0.0),
            (5, 0, 2.066667),
        ]
        result = shown.summarize(rows)
        self.assertEqual(result["discarded"], 3)
        self.assertEqual(result["discarded_generated"], 3)
        self.assertEqual(result["discarded_real"], 0)
        self.assertEqual(result["displayed_pairs"], 0)
        self.assertEqual(result["displayed"], 3)
        self.assertEqual(result["real"], 3)
        self.assertEqual(result["generated"], 0)
        self.assertEqual(result["late"], 2)
        self.assertEqual(result["max_ms"], 33.334)
        self.assertAlmostEqual(result["fps"], 2 / 0.066667)

    def test_stall_in_tail(self):
        rows = [(i, i % 2, 10 + i * 0.016) for i in range(100)] + [(100, 0, 12.0)]
        result = shown.summarize(rows)
        self.assertEqual(result["p95_ms"], 16)
        self.assertEqual(result["p99_ms"], 16)
        self.assertEqual(result["max_ms"], 416)
        self.assertEqual(result["late"], 1)

    def test_thresholds_at_six_decimal_precision(self):
        for hz, start, end, late in [
            (60, 1.075, 1.1, 0),
            (60, 100.0, 100.025, 0),
            (60, 100.0, 100.025001, 1),
            (120, 100.0, 100.0125, 0),
            (120, 100.0, 100.016667, 1),
        ]:
            with self.subTest(hz=hz, start=start, end=end):
                self.assertEqual(
                    shown.summarize([(1, 0, start), (2, 1, end)], hz)["late"], late
                )

    def test_reject_bad_display_evidence(self):
        valid = (1, 1, 1.0)
        for rows in [
            [],
            [valid],
            [(1, 1, 0.0), (2, 0, 0.0)],
            [valid, (2, 0, 0.0)],
            [valid, (3, 0, 1.1)],
            [valid, valid],
            [valid, (2, 2, 1.1)],
            [valid, (2, False, 1.1)],
            [valid, (2, 0, 1.0)],
            [valid, (2, 1, 0.0), (3, 0, 0.91)],
        ]:
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                shown.summarize(rows)
        for stamp in [-1.0, math.nan, math.inf, -math.inf, True]:
            with self.assertRaises(ValueError):
                shown.summarize([valid, (2, 0, stamp), (3, 1, 2.0)])
        for hz in [0, True, 60.1]:
            with self.assertRaises(ValueError):
                shown.summarize([valid, (2, 0, 1.25)], hz)

    def fixture(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        trace = folder / "pace.shown"
        (folder / "result.json").write_text(
            json.dumps(
                {
                    "name": "session_pacing",
                    "bgrun": "0",
                    "verdict": "OK",
                    "disturbed": [],
                }
            )
        )
        events = [{"ev": "app", "state": "active", "emu": False}]
        events.extend(
            {"ev": "mark", "name": name, "frame": i}
            for i, name in enumerate(["town", "field", "end"], start=101)
        )
        (folder / "events.ndjson").write_text(
            "".join(json.dumps(e) + "\n" for e in events)
        )
        # A late frame lies exactly on the field boundary. Two callbacks are
        # reordered. Targets are deliberately unrelated to actual presentation.
        rows = [
            "51\t0\t0.000000\t3.016667\t101\n",
            "50\t1\t0.000000\t3.000000\t101\n",
            "52\t1\t0.000000\t3.100000\t102\n",
            "53\t0\t0.000000\t3.116667\t102\n",
        ]
        trace.write_text("".join(rows))
        return trace, rows

    def test_field_crossing_counted_once(self):
        trace, _ = self.fixture()
        result = shown.inspect(trace)
        self.assertAlmostEqual(result["total"]["displayed_real_fps"], 10)
        self.assertIsNone(result["town"]["displayed_real_fps"])
        for name in ("town", "field"):
            self.assertEqual(result[name]["late"], 0)
            self.assertEqual(result[name]["generated"], 1)
            self.assertEqual(result[name]["real"], 1)
        self.assertEqual(result["total"]["late"], 1)
        self.assertEqual(result["total"]["displayed_pairs"], 2)
        self.assertEqual(result["between_ms"], 83.333)
        self.assertEqual(result["total"]["max_ms"], 83.333)
        self.assertAlmostEqual(result["total"]["fps"], 3 / 0.116667)

    def test_device_requires_real_activation_and_an_uninterrupted_route(self):
        trace, _ = self.fixture()
        folder = trace.parent
        result = folder / "result.json"
        result.write_text(json.dumps(dict(json.loads(result.read_text()), backend="device", bgrun=None)))
        events = [json.loads(s) for s in (folder / "events.ndjson").read_text().splitlines()]
        events[0].pop("emu")
        port = folder / "port.log"

        def record(entries):
            port.write_text("[dm] device log\n" + "".join("[dm] EV " + json.dumps(e) + "\n" for e in entries))

        record(events)
        self.assertEqual(shown.inspect(trace)["total"]["displayed_pairs"], 2)
        for bad in [
            events[1:],
            [dict(events[0], emu=True), *events[1:]],
            [*events[:2], {"ev": "app", "state": "resign"}, *events[2:]],
            [*events[:2], {"ev": "app", "state": "background"}, *events[2:]],
        ]:
            record(bad)
            with self.assertRaises(ValueError):
                shown.inspect(trace)

    def test_complete_tickets_but_no_displayed_pairs_in_town(self):
        trace, _ = self.fixture()
        events = trace.parent / "events.ndjson"
        events.write_text(
            events.read_text().replace("103", "104").replace("102", "103")
        )
        for discard in (0, 1):
            town = [
                f"{50 + i}\t{1 - i % 2}\t0.000000\t"
                f"{0 if i % 2 == discard else 3 + i / 60:.6f}\t{101 + i // 2}\n"
                for i in range(4)
            ]
            field = [
                "54\t1\t0.000000\t3.100000\t103\n",
                "55\t0\t0.000000\t3.116667\t103\n",
            ]
            trace.write_text("".join(town + field))
            with (
                self.subTest(discard=discard),
                self.assertRaisesRegex(
                    ValueError, "town has no complete displayed pair"
                ),
            ):
                shown.inspect(trace)

    def test_bad_pairs_and_short_writes(self):
        trace, rows = self.fixture()
        text = "".join(rows)
        for bad in [
            text[:-1],
            text + rows[0],
            "".join(rows[:-1]),
            text.replace("52\t1", "52\t0"),
            text.replace("53\t0", "54\t0"),
            text.replace("101\n", "102\n", 1),
        ]:
            trace.write_text(bad)
            with self.assertRaises(ValueError):
                shown.inspect(trace)

    def test_display_during_scene_change(self):
        trace, _ = self.fixture()
        meta = trace.parent / "result.json"
        meta.write_text(meta.read_text().replace("session_pacing", "scene_change"))
        events = trace.parent / "events.ndjson"
        events.write_text(
            events.read_text()
            .replace("field", "visit_01_83")
            .replace("103", "107")
            .replace("102", "106")
        )
        # The generated frames are 83 ms apart, with three ordinary frames
        # between the two pairs. The display never misses a refresh.
        steps = [
            (100, 0),
            (101, 1),
            (101, 0),
            (102, 0),
            (103, 0),
            (104, 0),
            (105, 1),
            (105, 0),
            (106, 1),
        ]
        rows = [
            f"{i}\t{gen}\t0.000000\t{1 + i / 60:.6f}\t{frame}\n"
            for i, (frame, gen) in enumerate(steps)
        ]
        trace.write_text("".join(rows))
        result = shown.inspect(trace, first_jump=True)
        self.assertEqual(result["unpaired_real"], 3)
        self.assertEqual(result["total"]["displayed"], 7)
        self.assertEqual(result["total"]["displayed_pairs"], 2)
        self.assertEqual(result["total"]["max_ms"], 16.667)
        with self.assertRaises(ValueError):
            shown.inspect(trace)
        for i in range(len(rows)):
            trace.write_text("".join(rows[:i] + rows[i + 1 :]))
            with self.subTest(missing=i), self.assertRaises(ValueError):
                shown.inspect(trace, first_jump=True)
        for bad in [
            rows[3].replace("\t0\t", "\t1\t"),
            rows[3].replace("102\n", "103\n"),
        ]:
            trace.write_text("".join(rows[:3] + [bad] + rows[4:]))
            with self.assertRaises(ValueError):
                shown.inspect(trace, first_jump=True)
        # Even consecutive tickets can hide a missing source frame.
        shortened = rows[:4] + rows[5:]
        trace.write_text("".join(str(i) + row[1:] for i, row in enumerate(shortened)))
        with self.assertRaises(ValueError):
            shown.inspect(trace, first_jump=True)

    def test_incomplete_or_background_runs(self):
        trace, _ = self.fixture()
        meta = trace.parent / "result.json"
        good = json.loads(meta.read_text())
        for change in [
            {"verdict": "RED"},
            {"bgrun": "1"},
            {"name": "unrelated"},
            {"disturbed": ["lost focus"]},
            {"disturbed": None},
        ]:
            meta.write_text(json.dumps(good | change))
            with self.assertRaises(ValueError):
                shown.inspect(trace)
        meta.write_text(json.dumps(good))
        path = trace.parent / "events.ndjson"
        events = path.read_text()
        for bad in [
            events.replace("active", "inactive"),
            events.replace("field", "town"),
            events.replace("102", "101"),
            events.splitlines()[0],
        ]:
            path.write_text(bad)
            with self.assertRaises(ValueError):
                shown.inspect(trace)


if __name__ == "__main__":
    unittest.main()
