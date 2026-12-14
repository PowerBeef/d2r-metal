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

    def test_silence(self):
        self.assertEqual(self.check(bytes(64), 1)["rms_dbfs"], [None, None])
        self.check(struct.pack("<hh", 0, 200), 1)
        self.check(struct.pack("<6h", 0, 0, 3000, 0, 0, 0), 0, "--channels", "6")

    def test_bad_input(self):
        for data in (b"", bytes(3), bytes(6)):
            self.check(data, 2)


if __name__ == "__main__":
    unittest.main()
