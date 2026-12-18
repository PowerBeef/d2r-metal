"""Find edge whitening and transient bright patches in full-resolution DM_FRAME_REC runs."""

import argparse
import itertools
import json
from collections import deque
from pathlib import Path

import motion_scan
import numpy as np

TILE = 8


def pulse_mask(before, current, after, *, floor=25, rise=15):
    """Compare tile means to spatial maxima from both real neighbours."""
    for value in (floor, rise):
        if (
            isinstance(value, (bool, np.bool_))
            or not isinstance(value, (int, np.integer))
            or not 0 <= int(value) <= 255
        ):
            raise ValueError("thresholds must be integers in 0..255")
    for grid in (before, current, after):
        if (
            type(grid) is not np.ndarray
            or grid.ndim != 2
            or not grid.size
            or grid.dtype != np.uint8
            or grid.shape != before.shape
        ):
            raise ValueError("expected matching nonempty 2D uint8 arrays")
    delta = current.astype(np.int16) - np.maximum(before, after)
    return (current >= int(floor)) & (delta >= int(rise))


def tiles(frame):
    """The weakest RGB channel suppresses saturated lights. Ignore alpha and RGB/BGR order."""
    grey = np.minimum(frame[..., 0], frame[..., 1])
    np.minimum(grey, frame[..., 2], out=grey)
    h, w = grey.shape
    if h % TILE or w % TILE:
        grey = np.pad(grey, ((0, -h % TILE), (0, -w % TILE)))
    blocks = grey.reshape(grey.shape[0] // TILE, TILE, -1, TILE)
    counts = np.minimum(TILE, h - np.arange(0, h, TILE))[:, None] * np.minimum(
        TILE, w - np.arange(0, w, TILE)
    )
    mean = (blocks.sum(axis=(1, 3), dtype=np.uint16) // counts).astype(np.uint8)
    white = (mean >= 140) | (
        (blocks >= 170).sum(axis=(1, 3), dtype=np.uint8) * 2 >= counts
    )
    return mean, white


def surroundings(grid):
    """Allow the camera to move three tiles in any direction between real frames."""
    for axis in (0, 1):
        pad = [(0, 0), (0, 0)]
        pad[axis] = (3, 3)
        view = np.lib.stride_tricks.sliding_window_view(np.pad(grid, pad), 7, axis=axis)
        grid = view.max(axis=-1)
    return grid


def patches(mask, mean, signal, w, h):
    """Group eight-connected tiles. Label lower HUD candidates for manual exclusion."""
    if mask.sum() > mask.size * 0.1:
        yield {
            "signal": signal,
            "region": "wide",
            "tiles": int(mask.sum()),
            "box": [0, 0, w, h],
        }
        return
    ys, xs = np.nonzero(mask)
    pending = set(zip(ys.tolist(), xs.tolist()))
    while pending:
        group = [pending.pop()]
        for y, x in group:
            for r in range(y - 1, y + 2):
                for c in range(x - 1, x + 2):
                    if (r, c) in pending:
                        pending.remove((r, c))
                        group.append((r, c))
        if len(group) < 4:
            continue
        yy, xx = zip(*group)
        left, top = min(xx) * TILE, min(yy) * TILE
        right, bottom = min(w, (max(xx) + 1) * TILE), min(h, (max(yy) + 1) * TILE)
        if left > 0.2 * w and top > 0.2 * h and right < 0.8 * w and bottom < 0.8 * h:
            continue
        hud = left > 0.11 * w and right < 0.89 * w and top > 0.80 * h
        yield {
            "signal": signal,
            "region": "hud" if hud else "edge",
            "tiles": len(group),
            "box": [left, top, right, bottom],
            "peak": int(mean[yy, xx].max()),
        }


def scan(rows, data):
    """Scan white regions even at the endpoints and across multiple displayed frames."""
    n, h, w, _ = data.shape
    real = [i for i, row in enumerate(rows) if row["kind"] == "real"]
    if len(real) < 3 or n != len(rows):
        raise ValueError("need at least three real frames and matching index")
    for prev, curr in itertools.pairwise(rows):
        if prev["kind"] == curr["kind"] == "gen":
            raise ValueError("consecutive generated frames")
        if int(curr["frame"]) != int(prev["frame"]) + (prev["kind"] == "real"):
            raise ValueError("mismatched submission numbers")
    hits = []
    generated = 0
    # Two real frames and at most one intervening generated frame are enough
    # to judge the next triplets. Never retain the whole clip in memory.
    history = deque(maxlen=2)
    pending = None

    def record(i, mean, mask, signal, **context):
        for hit in patches(mask, mean, signal, w, h):
            hits.append(
                dict(
                    index=i,
                    ticket=int(rows[i]["ticket"]),
                    kind=rows[i]["kind"],
                    **context,
                    **hit,
                )
            )

    for i, row in enumerate(rows):
        mean, white = tiles(data[i])
        record(i, mean, white, "white")
        if row["kind"] == "gen":
            pending = mean
            continue
        after = surroundings(mean)
        if pending is not None and history:
            a, _, before = history[-1]
            record(
                i - 1,
                pending,
                pulse_mask(before, pending, after),
                "pulse",
                neighbours=[a, i],
            )
            generated += 1
        pending = None
        if len(history) == 2:
            (a, _, before), (b, current, _) = history
            record(
                b,
                current,
                pulse_mask(before, current, after),
                "pulse",
                neighbours=[a, i],
            )
        history.append((i, mean, after))
    if n > len(real) and not generated:
        raise ValueError("no bracketed generated frames")
    return {
        "width": w,
        "height": h,
        "frames": n,
        "real": len(real),
        "real_triplets": len(real) - 2,
        "generated_triplets": generated,
        "unbracketed_generated": n - len(real) - generated,
        "candidates": sorted(hits, key=lambda hit: hit["index"]),
    }


def inspect(prefix):
    """Require the matching foreground scenario result and the recorder drain event."""
    folder = Path(prefix).parent
    result = json.loads((folder / "result.json").read_text())
    if result["verdict"] != "OK" or result["disturbed"] or result["bgrun"] != "0":
        raise ValueError("require a successful undisturbed foreground run")
    with open(str(prefix) + ".tsv") as index:
        if index.readline().split()[-1] not in {"70", "71", "80", "81"}:
            raise ValueError("expected RGBA8 or BGRA8")
    _, _, rows, data = motion_scan.recording(str(prefix))
    with (folder / "events.ndjson").open() as stream:
        (rec,) = (e for e in map(json.loads, stream) if e["ev"] == "frame_rec")
    if rec["complete"] != 1 or rec["dropped"] != 0 or rec["frames"] != len(rows):
        raise ValueError("incomplete recording or count mismatch")
    return scan(rows, data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prefix", help="scenario recording prefix without .raw or .tsv")
    try:
        print(json.dumps(inspect(parser.parse_args().prefix), indent=2))
    except (OSError, ValueError, KeyError, IndexError) as exc:
        parser.exit(1, f"【红】 Cannot judge recording: {exc}\n")
