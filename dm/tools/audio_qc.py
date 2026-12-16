#!/usr/bin/env python3
"""Measure raw interleaved 48 kHz signed little-endian PCM16 from the host audio taps."""

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

RATE = 48000


def measure(path, channels):
    """Bound memory to one second of input. Count uninterrupted digital silence across reads."""
    peak = np.zeros(channels, dtype=int)
    rails = np.zeros(channels, dtype=int)
    total = np.zeros(channels)
    energy = np.zeros(channels)
    frames = tail = longest = 0
    with path.open("rb") as stream:
        while data := stream.read(RATE * channels * 2):
            if len(data) % (channels * 2):
                raise ValueError("partial PCM frame")
            x = np.frombuffer(data, dtype="<i2").reshape(-1, channels).astype(np.float64)
            frames += len(x)
            total += x.sum(axis=0)
            energy += (x * x).sum(axis=0)
            peak = np.maximum(peak, np.abs(x).max(axis=0))
            rails += ((x == 32767) | (x == -32768)).sum(axis=0)
            active = np.flatnonzero(x.any(axis=1))
            if len(active):
                longest = max(longest, tail + int(active[0]), int(np.diff(active).max(initial=1)) - 1)
                tail = len(x) - 1 - int(active[-1])
            else:
                tail += len(x)
    if not frames:
        raise ValueError("empty PCM file")
    rms = np.sqrt(energy / frames)
    return {
        "frames": frames,
        "rate": RATE,
        "seconds": frames / RATE,
        "channels": channels,
        "longest_zero_ms": max(longest, tail) * 1000 / RATE,
        "peak": peak.astype(int).tolist(),
        "rail_samples": rails.tolist(),
        "dc": (total / frames / 32768).tolist(),
        "rms_dbfs": [round(20 * math.log10(v / 32768), 3) if v else None for v in rms],
    }


def compare_downmix(source: Path, stereo: Path, frames: int) -> dict:
    """Verify the complete stereo tap against the aligned start of the 5.1 tap."""
    input_bytes = source.stat().st_size
    if not input_bytes or input_bytes % 12:
        raise ValueError("empty or partial 5.1 input frame")
    queued = input_bytes // 12 - frames
    if queued < 0:
        raise ValueError("5.1 input shorter than stereo output")
    mismatches = compared = 0
    first = None
    with source.open("rb") as src, stereo.open("rb") as dst:
        while compared < frames:
            count = min(RATE, frames - compared)
            raw, out = src.read(count * 12), dst.read(count * 4)
            if len(raw) != count * 12 or len(out) != count * 4:
                raise ValueError("capture shortened during comparison")
            # Q15 coefficients and arithmetic shift from hle_audio.c. LFE is omitted.
            x = np.frombuffer(raw, dtype="<i2").reshape(-1, 6).astype(np.int64)
            expected = (23170 * x[:, :2] + 16384 * (x[:, 2:3] + x[:, 4:6])) >> 15
            actual = np.frombuffer(out, dtype="<i2").reshape(-1, 2)
            diff = np.flatnonzero((actual != expected.clip(-32768, 32767)).any(axis=1))
            if len(diff) and first is None:
                first = compared + int(diff[0])
            mismatches += len(diff)
            compared += count
        if dst.read(1) or source.stat().st_size != input_bytes:
            raise ValueError("capture changed during comparison")
    return {
        "compared_frames": compared,
        "unplayed_input_frames": queued,
        "mismatched_frames": mismatches,
        "first_mismatch": first,
    }


def limit(value):
    n = float(value)
    if not math.isfinite(n) or n < 0:
        raise argparse.ArgumentTypeError("expected a nonnegative finite limit")
    return n


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("pcm", type=Path)
    ap.add_argument("--channels", type=int, choices=range(1, 9), default=2)
    ap.add_argument("--min-seconds", type=limit, default=0)
    ap.add_argument("--max-zero-ms", type=limit)
    ap.add_argument("--max-rail-samples", type=limit, help="total hits on either PCM rail")
    ap.add_argument("--mix-input-51", type=Path, help="check stereo against the same run's 6-channel PCM16 input")
    ap.add_argument("--max-queued-frames", type=int, default=0, help="allowed unplayed 5.1 tail in frames (default 0)")
    args = ap.parse_args(argv)
    if args.mix_input_51 and args.channels != 2:
        ap.error("--mix-input-51 requires stereo output")
    if args.max_queued_frames < 0 or (args.max_queued_frames and not args.mix_input_51):
        ap.error("--max-queued-frames requires --mix-input-51 and a nonnegative frame count")
    report: dict[str, object] = {"name": "audio-qc", "schema": "audio-qc/1"}
    issues = []
    try:
        m = measure(args.pcm, args.channels)
        if args.mix_input_51:
            mix = compare_downmix(args.mix_input_51, args.pcm, m["frames"])
            report["downmix"] = mix
            if mix["mismatched_frames"]:
                issues.append("stereo differs from the 5.1 downmix")
            if mix["unplayed_input_frames"] > args.max_queued_frames:
                issues.append("unplayed 5.1 tail exceeds limit")
    except (OSError, ValueError) as exc:
        report.update(verdict="ERROR", reason=str(exc))
        print("RESULT " + json.dumps(report))
        return 2
    if not any(m["peak"]):
        issues.append("silent capture")
    elif args.channels == 2 and not all(m["peak"]):
        issues.append("silent stereo channel")
    if m["seconds"] < args.min_seconds:
        issues.append("capture too short")
    if args.max_zero_ms is not None and m["longest_zero_ms"] > args.max_zero_ms:
        issues.append("digital silence exceeds limit")
    if args.max_rail_samples is not None and sum(m["rail_samples"]) > args.max_rail_samples:
        issues.append("rail samples exceed limit")
    report.update(verdict="RED" if issues else "OK", issues=issues, **m)
    print("RESULT " + json.dumps(report, allow_nan=False))
    return int(bool(issues))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
