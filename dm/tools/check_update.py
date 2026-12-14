#!/usr/bin/env python3
"""Compare an extracted update with the supported build without installing or running it."""

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import install


def compare(root: Path) -> dict[str, Any]:
    """Read only this candidate. A fallback to the installed copy could mask a different build."""
    if not (root / "ExeFS").is_dir() and (root / "Update").is_dir():
        root = root / "Update"
    exe = root / "ExeFS"
    data = root / "RomFS" / "data"
    missing = []
    modules = {}
    for name, expected in install.EXEFS_SHA.items():
        path = exe / name
        if not path.is_file():
            missing.append("ExeFS/" + name)
            continue
        digest = install.sha256(path)
        modules[name] = {"sha256": digest, "matches": digest == expected}
    if not (data / "build_manifest.psv").is_file():
        missing.append("RomFS/data/build_manifest.psv")
    sizes = {p.name: p.stat().st_size for p in sorted(data.glob("*.data")) if p.is_file()}
    missing.extend("RomFS/data/" + name for name in install.ROMFS_SIZES if name not in sizes)
    changed = {
        name: {"expected": size, "observed": sizes[name]}
        for name, size in install.ROMFS_SIZES.items()
        if name in sizes and size != sizes[name]
    }
    extra = sorted(sizes.keys() - install.ROMFS_SIZES.keys())
    differs = changed or any(not m["matches"] for m in modules.values())
    verdict = "INCOMPLETE" if missing else "DIFFERENT" if differs else "MATCH"
    return {
        "reference": install.VERSION,
        "verdict": verdict,
        "modules": modules,
        "missing": missing,
        "archive_sizes": sizes,
        "changed_sizes": changed,
        "additional_archives": extra,
    }


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="extracted Update folder or its direct parent")
    args = parser.parse_args(argv)
    try:
        result = compare(args.folder)
    except OSError as error:
        result = {"verdict": "ERROR", "reason": str(error)}
    print("RESULT " + json.dumps(result, sort_keys=True))
    return {"MATCH": 0, "DIFFERENT": 1, "ERROR": 2, "INCOMPLETE": 3}[result["verdict"]]


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
