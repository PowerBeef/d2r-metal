"""Check the selected Warlock tab and skill icons in a 1440p pc_skills_mac run."""

import argparse
import itertools
import json
from pathlib import Path

import numpy as np
from PIL import Image

PAGES = ("chaos", "eldritch", "demon", "general", "returned")


def verify(images):
    """Check the selection diamond and content separately, with no reference art."""
    if len(images) != len(PAGES):
        raise ValueError("expected five screenshots")
    trees = []
    for page, index, image in zip(PAGES, (0, 1, 2, 3, 0), images, strict=True):
        if image.shape != (1440, 2560, 3) or image.dtype != np.uint8:
            raise ValueError(f"{page} needs a 2560 x 1440 RGB image")
        selected = []
        for i, x in enumerate((982, 1180, 1380, 1578)):
            marker = image[192:210, x - 12 : x + 12].astype(np.int16)
            if np.count_nonzero(marker[:, :, 2] - marker[:, :, 0] > 45) >= 8:
                selected.append(i)
        if selected != [index]:
            raise ValueError(f"{page} selection mismatch, saw {selected}")
        # Exclude the tab strip, tooltip area, HUD and animated world.
        trees.append(image[250:735, 900:1570].astype(np.int16))

    def changed(a, b):
        return float(np.mean(np.max(np.abs(a - b), axis=2) > 30))

    distances = {
        f"{PAGES[i]}-{PAGES[j]}": changed(trees[i], trees[j])
        for i, j in itertools.combinations(range(4), 2)
    }
    for pair, difference in distances.items():
        if difference < 0.03:
            raise ValueError(f"{pair} content did not change enough")
    restored = changed(trees[0], trees[-1])
    if restored > 0.02:
        raise ValueError("original skill tree did not return")
    return {"changed_fraction": distances, "return_difference": restored}


def inspect(folder):
    meta = json.loads((folder / "result.json").read_text())
    if (
        meta["name"] != "pc_skills_mac"
        or meta["verdict"] != "OK"
        or meta["disturbed"] != []
        or meta["bgrun"] != "0"
    ):
        raise ValueError("expected an undisturbed foreground pc_skills_mac run")
    images = []
    for page in PAGES:
        with Image.open(folder / (page + ".png")) as image:
            images.append(np.asarray(image.convert("RGB")))
    return verify(images)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    try:
        print(json.dumps(inspect(parser.parse_args().folder), indent=2))
    except (OSError, KeyError, ValueError) as exc:
        parser.exit(1, f"【红】 Skill tabs unverified: {exc}\n")
