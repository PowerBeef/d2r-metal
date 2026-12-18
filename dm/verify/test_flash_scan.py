"""Exercise edge-flash detection and the evidence boundary with synthetic RGBA recordings."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import flash_scan as flash


def sequence(kinds="rgrgr"):
    frame = 20
    rows = []
    for i, kind in enumerate(kinds):
        rows.append(
            {
                "index": i,
                "ticket": 50 + i,
                "frame": frame,
                "kind": "real" if kind == "r" else "gen",
                "target_s": i / 60,
            }
        )
        frame += kind == "r"
    return rows, np.zeros((len(rows), 144, 256, 4), dtype=np.uint8)


class FlashScan(unittest.TestCase):
    def test_signed_difference_and_thresholds(self):
        a = np.array([[10, 9, 200, 10, 240, 0]], np.uint8)
        b = np.array([[25, 24, 50, 50, 255, 255]], np.uint8)
        c = np.array([[10, 9, 10, 200, 245, 0]], np.uint8)
        snapshots = [x.copy() for x in (a, b, c)]
        result = flash.pulse_mask(a, b, c)
        self.assertEqual(result.dtype, np.dtype(bool))
        np.testing.assert_array_equal(
            result, [[True, False, False, False, False, True]]
        )
        np.testing.assert_array_equal(
            flash.pulse_mask(a, b, c, floor=255, rise=255), [[False] * 5 + [True]]
        )
        for src, copy in zip((a, b, c), snapshots):
            np.testing.assert_array_equal(src, copy)

    def test_invalid_threshold_or_grid(self):
        ok = np.zeros((1, 2), np.uint8)
        for other in (None, ok.T, ok[0], ok[:0], ok.astype(np.int16)):
            with self.assertRaises(ValueError):
                flash.pulse_mask(ok, ok, other)
        for value in (True, np.bool_(True), -1, 256, 1.2):
            for key in ("floor", "rise"):
                with self.assertRaises(ValueError):
                    flash.pulse_mask(ok, ok, ok, **{key: value})  # pyright: ignore[reportArgumentType]

    def test_small_duplicate_and_narrow_rim(self):
        rows, data = sequence()
        data[1, 48:64, 40:56, :3] = 60
        data[3, 48:112, -8:, :3] = 33
        result = flash.scan(rows, data)
        self.assertEqual(result["generated_triplets"], 2)
        self.assertEqual(result["real_triplets"], 1)
        self.assertEqual(
            [hit["box"] for hit in result["candidates"]],
            [[40, 48, 56, 64], [248, 48, 256, 112]],
        )
        self.assertEqual(
            [hit["neighbours"] for hit in result["candidates"]], [[0, 2], [2, 4]]
        )

    def test_real_neighbours_and_generated_endpoints(self):
        rows, data = sequence("grgrgrg")
        data[2:5, 48:64, :16, :3] = 50
        result = flash.scan(rows, data)
        self.assertEqual(result["unbracketed_generated"], 2)
        (hit,) = result["candidates"]
        self.assertEqual(
            (hit["index"], hit["kind"], hit["neighbours"]), (3, "real", [1, 5])
        )

    def test_sustained_white_partial_tiles_and_cut(self):
        rows, data = sequence("rrr")
        data = data[:, :139, :251, :]
        data[:2, 128:, 240:, :3] = 240
        data[2, :, :, :3] = 255
        result = flash.scan(rows, data)
        self.assertEqual(result["generated_triplets"], 0)
        self.assertEqual(
            [h["box"] for h in result["candidates"][:2]], [[240, 128, 251, 139]] * 2
        )
        self.assertEqual(result["candidates"][-1]["region"], "wide")

    def test_motion_colour_hud_and_interior(self):
        rows, data = sequence("rgrgr")
        for i in range(5):
            data[i, 40:56, 8 * i : 8 * i + 16, :3] = 60
        data[:, :, :, -1] = 255
        data[:, :, 0:32, 0] = 255
        data[:, 64:80, 120:136, :3] = 220
        data[:, 120:136, 120:136, :3] = 200
        hits = flash.scan(rows, data)["candidates"]
        self.assertEqual([h["region"] for h in hits], ["hud"] * 5)

    def test_unusable_triplets(self):
        for kinds in ("rgr", "grrr", "rggrr"):
            with self.assertRaises(ValueError):
                flash.scan(*sequence(kinds))
        rows, data = sequence()
        rows[1]["frame"] += 1
        with self.assertRaises(ValueError):
            flash.scan(rows, data)

    def test_foreground_and_recorder_evidence(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        prefix = folder / "edge"
        rows, data = sequence()
        data.tofile(prefix.with_suffix(".raw"))
        index = "# w 256 h 144 format 70\n" + "\t".join(rows[0]) + "\n"
        index += "".join("\t".join(map(str, row.values())) + "\n" for row in rows)
        prefix.with_suffix(".tsv").write_text(index)

        def inspect(**changes):
            event = {"ev": "frame_rec", "frames": 5, "dropped": 0, "complete": 1}
            result = {"verdict": "OK", "disturbed": False, "bgrun": "0"}
            for key, value in changes.items():
                (result if key in result else event)[key] = value
            (folder / "events.ndjson").write_text(json.dumps(event) + "\n")
            (folder / "result.json").write_text(json.dumps(result))
            return flash.inspect(prefix)

        self.assertEqual(inspect()["frames"], 5)
        for bad in (
            {"disturbed": True},
            {"bgrun": "1"},
            {"verdict": "FAIL"},
            {"frames": 4},
            {"dropped": 1},
            {"complete": 0},
        ):
            with self.assertRaises(ValueError):
                inspect(**bad)
        for broken in (
            index.replace("format 70", "format 115"),
            index.replace("\t51\t", "\t55\t"),
            index[:-1],
        ):
            prefix.with_suffix(".tsv").write_text(broken)
            with self.assertRaises(ValueError):
                inspect()


if __name__ == "__main__":
    unittest.main()
