"""Synthetic fixtures for host PCM diagnostics. No audio hardware or game assets required."""

import contextlib
import io
import json
import struct
import tempfile
import unittest
from pathlib import Path

import audio_qc as qc


class AudioQC(unittest.TestCase):
    def check(self, data, code, *opts):
        with tempfile.TemporaryDirectory() as root, contextlib.redirect_stdout(io.StringIO()) as out:
            path = Path(root, "test audio.pcm")
            path.write_bytes(data)
            rc = qc.main([str(path), *opts])
        self.assertEqual(rc, code, out.getvalue())
        self.assertTrue(out.getvalue().startswith("RESULT "))
        result = json.loads(out.getvalue()[7:])
        self.assertEqual(result["verdict"], ["OK", "RED", "ERROR"][code])
        return result

    def test_signal(self):
        data = struct.pack("<hhhh", 16384, -8192, -16384, 8192) * 24000
        result = self.check(data, 0, "--min-seconds", "1")
        self.assertEqual(result["rms_dbfs"], [-6.021, -12.041])
        self.assertEqual(result["dc"], [0, 0])
        self.assertEqual(result["longest_zero_ms"], 0)
        self.check(data, 1, "--min-seconds", "2")

    def test_rails(self):
        data = struct.pack("<hh", -32768, 32767)
        result = self.check(data, 1, "--max-rail-samples", "1")
        self.assertEqual(result["peak"], [32768, 32767])
        self.assertEqual(result["rail_samples"], [1, 1])
        self.check(data, 0, "--max-rail-samples", "2")

    def test_zero_run_across_blocks(self):
        active = struct.pack("<hh", 100, -100)
        data = active * 47520 + bytes(4 * 48960) + active
        self.assertEqual(self.check(data, 1, "--max-zero-ms", "1019")["longest_zero_ms"], 1020)
        self.assertEqual(self.check(active + bytes(192), 0)["longest_zero_ms"], 1)

    def test_single_channel_breaks_silence_at_read_boundary(self):
        zero = bytes(4)
        data = (
            zero * 47999
            + struct.pack("<hh", 1000, 0)  # Left on the last frame of block one
            + zero * 48000
            + struct.pack("<hh", 0, -1000)  # Right on the first frame of block three
            + zero * 60000  # Longest run crosses a block boundary and ends at EOF
        )
        for limit, code in (("1250", 0), ("1249", 1)):
            result = self.check(data, code, "--max-zero-ms", limit)
            self.assertEqual(result["longest_zero_ms"], 1250)

    def test_silence(self):
        self.assertEqual(self.check(bytes(64), 1)["rms_dbfs"], [None, None])
        self.check(struct.pack("<hh", 0, 200), 1)
        self.check(struct.pack("<6h", 0, 0, 3000, 0, 0, 0), 0, "--channels", "6")

    def test_bad_input(self):
        for data in (b"", bytes(3), bytes(6)):
            self.check(data, 2)

    def compare(self, source, data, code, tail=0):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root, "source 51.pcm")
            path.write_bytes(source)
            return self.check(data, code, "--mix-input-51", str(path), "--max-queued-frames", str(tail))

    def test_exact_downmix_at_block_boundary(self):
        source = struct.pack("<6h", 16384, -16384, 300, 32767, 400, -500)
        stereo = struct.pack("<2h", 11935, -11685)
        silent = bytes(4 * 48000)
        data = silent + stereo
        signal = bytes(12 * 48000) + source
        match = self.compare(signal, data, 0)["downmix"]
        self.assertEqual(match["compared_frames"], 48001)
        self.assertIsNone(match["first_mismatch"])
        diff = self.compare(signal, silent + struct.pack("<2h", -11685, 11935), 1)["downmix"]
        self.assertEqual((diff["first_mismatch"], diff["mismatched_frames"]), (48000, 1))

    def test_saturates_and_rounds_negative_values(self):
        source = struct.pack("<6h", *([32767] * 6)) + struct.pack("<6h", *([-32768] * 6))
        source += struct.pack("<6h", -1, 1, 0, -32768, 0, 0)
        stereo = struct.pack("<6h", 32767, 32767, -32768, -32768, -1, 0)
        self.assertEqual(self.compare(source, stereo, 0)["downmix"]["mismatched_frames"], 0)

    def test_queued_tail_and_delayed_or_invalid_captures(self):
        source = struct.pack("<6h", 0, 0, 2048, 0, 0, 0)
        frame = struct.pack("<2h", 1024, 1024)
        self.compare(source * 2, frame, 1)
        self.assertEqual(self.compare(source * 2, frame, 0, 1)["downmix"]["unplayed_input_frames"], 1)
        self.compare(source * 2, bytes(4) + frame, 1)
        self.compare(bytes(12), bytes(4), 1)
        self.compare(source + b"x", frame, 2)
        self.compare(source, frame * 2, 2)


if __name__ == "__main__":
    unittest.main()
