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
    args = ap.parse_args(argv)
    report: dict[str, object] = {"name": "audio-qc", "schema": "audio-qc/1"}
    try:
        m = measure(args.pcm, args.channels)
    except (OSError, ValueError) as exc:
        report.update(verdict="ERROR", reason=str(exc))
        print("RESULT " + json.dumps(report))
        return 2
    issues = []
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
