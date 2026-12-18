"""Measure generated and real presentations on a foreground walk or scene change."""

import argparse
import itertools
import json
import math
from pathlib import Path


def summarize(rows, hz=60):
    """Summarize consecutive (ticket, generated, shown_s) records, keeping discards."""
    if type(hz) is not int or hz <= 0:
        raise ValueError("refresh rate must be a positive integer")
    previous = None
    timestamps = []
    generated = discarded = discarded_generated = displayed_pairs = 0
    previous_generated_shown = False
    for ticket, gen, shown in rows:
        if (
            type(ticket) is not int
            or ticket < 0
            or (previous is not None and ticket != previous + 1)
        ):
            raise ValueError("missing, repeated or unordered presentation ticket")
        previous = ticket
        if type(gen) is not int or gen not in (0, 1):
            raise ValueError("invalid generation flag")
        if type(shown) not in (float, int) or not math.isfinite(shown) or shown < 0:
            raise ValueError("invalid presentation timestamp")
        if previous_generated_shown and not gen and shown > 0:
            displayed_pairs += 1
        previous_generated_shown = gen == 1 and shown > 0
        if shown == 0:
            discarded += 1
            discarded_generated += gen
            continue
        # The producer prints exactly six decimal places. Compare integer
        # microseconds so an exact 1.5-refresh interval stays on the boundary.
        us = round(shown * 1_000_000)
        if not us or (timestamps and us <= timestamps[-1]):
            raise ValueError("non-increasing presentation times")
        timestamps.append(us)
        generated += gen
    if len(timestamps) < 2:
        raise ValueError("need at least two displayed frames")
    gaps = [b - a for a, b in itertools.pairwise(timestamps)]
    ordered = sorted(gaps)
    return {
        "displayed": len(timestamps),
        "real": len(timestamps) - generated,
        "generated": generated,
        "displayed_pairs": displayed_pairs,
        "discarded": discarded,
        "discarded_generated": discarded_generated,
        "discarded_real": discarded - discarded_generated,
        "late": sum(gap * hz > 1_500_000 for gap in gaps),
        "p95_ms": ordered[math.ceil(0.95 * len(gaps)) - 1] / 1000,
        "p99_ms": ordered[math.ceil(0.99 * len(gaps)) - 1] / 1000,
        "max_ms": ordered[-1] / 1000,
        "fps": len(gaps) * 1_000_000 / (timestamps[-1] - timestamps[0]),
    }


def marked_window(folder, first_jump):
    """Only accept undisturbed interactive runs with ordered, unique route markers."""
    result = json.loads((folder / "result.json").read_text())
    scenarios = ("scene_change", "scene_soak") if first_jump else ("session_pacing",)
    if (
        result["name"] not in scenarios
        or result["verdict"] != "OK"
        or result["bgrun"] != "0"
        or result["disturbed"] != []
    ):
        raise ValueError("require a successful undisturbed foreground run")
    marks = []
    active = False
    with (folder / "events.ndjson").open() as stream:
        for event in map(json.loads, stream):
            if (
                event["ev"] == "app"
                and event["state"] == "active"
                and event.get("emu") is False
            ):
                active = True
            if event["ev"] == "mark":
                name, frame = event["name"], event["frame"]
                if (
                    not active
                    or type(frame) is not int
                    or frame < 1
                    or (marks and frame <= marks[-1][1])
                ):
                    raise ValueError("expected ordered frame marks after activation")
                marks.append((name, frame))
    names = [name for name, _ in marks]
    if first_jump:
        if names[:2] != ["town", "visit_01_83"]:
            raise ValueError("expected town and first area 83 markers")
        return [frame for _, frame in marks[:2]]
    if names != ["town", "field", "end"]:
        raise ValueError("expected town, field and end markers")
    return [frame for _, frame in marks]


def read_trace(path, first, end, *, mixed=False):
    """Restore ticket order even when presented callbacks arrive out of order."""
    samples = []
    lo, hi = (first - 1, end + 1) if mixed else (first, end)
    with path.open() as stream:
        for line in stream:
            if not line.endswith("\n"):
                raise ValueError("truncated presentation row")
            ticket, gen, _target, shown, frame = line.rstrip("\n").split("\t")
            frame = int(frame)
            if lo <= frame < hi:
                samples.append((int(ticket), int(gen), float(shown), frame))
    samples.sort()
    # Check both neighboring frames in mixed mode. Otherwise a missing first
    # ticket can look like a legitimate frame without interpolation.
    if mixed:
        if not samples or samples[0][3] != first - 1 or samples[-1][3] != end:
            raise ValueError("need trace coverage on both sides of the jump")
        if any(b[0] != a[0] + 1 for a, b in itertools.pairwise(samples)):
            raise ValueError("incomplete or repeated jump tickets")
        samples = [row for row in samples if first <= row[3] < end]
    groups = itertools.groupby(samples, key=lambda row: row[3])
    for expected, (frame, rows) in zip(range(first, end), groups, strict=True):
        flags = tuple(row[1] for row in rows)
        if frame != expected or not (flags == (1, 0) or (mixed and flags == (0,))):
            raise ValueError("missing or invalid source frame presentations")
    return [(ticket, gen, shown) for ticket, gen, shown, _ in samples]


def inspect(path, hz=60, *, first_jump=False):
    """Allow loading frames on a jump. Count the field crossing once on a walk."""
    marks = marked_window(path.parent, first_jump)
    if first_jump:
        first, end = marks
        rows = read_trace(path, first, end, mixed=True)
        return {
            "refresh_hz": hz,
            "source_frames": end - first,
            "unpaired_real": end - first - sum(gen for _, gen, _ in rows),
            "total": summarize(rows, hz),
        }
    first, field, end = marks
    rows = read_trace(path, first, end)
    middle = 2 * (field - first)
    whole = summarize(rows, hz)
    town = summarize(rows[:middle], hz)
    wild = summarize(rows[middle:], hz)
    for name, segment in (("town", town), ("field", wild)):
        if not segment["displayed_pairs"]:
            raise ValueError(
                f"{name} has no complete displayed pair, "
                f"{segment['discarded_generated']} generated and "
                f"{segment['discarded_real']} real frames discarded"
            )
    left = next(t for _, _, t in reversed(rows[:middle]) if t)
    right = next(t for _, _, t in rows[middle:] if t)
    return {
        "refresh_hz": hz,
        "town": town,
        "field": wild,
        "between_ms": round((right - left) * 1000, 3),
        "total": whole,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "trace", type=Path, help="DM_LINK_TRACE .shown file next to result.json"
    )
    parser.add_argument("--hz", type=int, default=60)
    parser.add_argument(
        "--first-jump",
        action="store_true",
        help="allow real-only frames while loading area 83",
    )
    args = parser.parse_args()
    try:
        report = inspect(args.trace, args.hz, first_jump=args.first_jump)
        print(json.dumps(report, indent=2, allow_nan=False))
    except (OSError, ValueError, KeyError, TypeError, OverflowError) as exc:
        parser.exit(1, f"【红】 Unjudged presentation trace: {exc}\n")
