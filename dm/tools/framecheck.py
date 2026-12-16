"""Detect missing scene content in a steady, lit Mac game frame without storing a reference image."""

from __future__ import annotations

import argparse
import math
import stat
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from PIL import Image

Stamp = tuple[int, int, int, int, int]


def stamp(path: Path) -> Stamp | None:
    """Remember existing output so a stale screenshot cannot pass a new run."""
    try:
        st = path.lstat()
    except FileNotFoundError:
        return None
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns


def measure(image: Image.Image) -> tuple[bool, str]:
    """Require distributed midtones and contrast. Bright HUD glyphs alone are insufficient."""
    hist = image.convert("L").histogram()
    count = sum(hist)
    if not count:
        return False, "empty image"

    def percentile(p: int) -> int:
        cumulative = 0
        for value, n in enumerate(hist):
            cumulative += n
            if 100 * cumulative >= p * count:
                return value
        return 255

    # Coarse bins ignore the small differences near black that a raw entropy test rewards.
    bins = [sum(hist[i : i + 8]) / count for i in range(0, 256, 8)]
    entropy = -sum(p * math.log2(p) for p in bins if p)
    midtones = sum(hist[8:200]) / count
    spread = percentile(95) - percentile(5)
    ok = midtones >= 0.10 and entropy >= 1.1 and spread >= 16
    detail = f"{image.width}x{image.height}, midtones {midtones:.1%}, entropy {entropy:.2f}, p95-p05 {spread}"
    return ok, detail


def check(path: Path, before: Stamp | None = None) -> tuple[bool, str]:
    """Read a single finished PNG. Missing, stale and incomplete captures fail closed."""
    from PIL import Image

    try:
        current = stamp(path)
        if current is None or not stat.S_ISREG(path.lstat().st_mode):
            return False, "expected a regular PNG file"
        if current == before:
            return False, "screenshot unchanged since run started"
        with Image.open(path, formats=["PNG"]) as image:
            image.verify()
        with Image.open(path, formats=["PNG"]) as image:
            verdict = measure(image)
        if stamp(path) != current:
            return False, "screenshot changed while reading"
        return verdict
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
        return False, f"invalid screenshot ({type(error).__name__})"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("png", type=Path, nargs="+")
    failed = False
    for path in parser.parse_args().png:
        ok, detail = check(path)
        print(f"{'OK' if ok else '【红】'} {path.name} {detail}")
        failed |= not ok
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
