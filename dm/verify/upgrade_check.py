"""Detect changes to a disposable character, shared stash or settings during installation."""

import argparse
import hashlib
import os
import stat
from pathlib import Path


def snapshot(root: Path) -> dict[str, str]:
    """Hash the complete offline fixture without following links or printing player data."""
    hashes = {}
    required = {".d2s", ".d2i", "Settings/Settings.json"}

    def walk(parent, prefix):
        for name in os.listdir(parent):
            rel = prefix + name
            mode = os.stat(name, dir_fd=parent, follow_symlinks=False).st_mode
            if stat.S_ISDIR(mode):
                child = os.open(name, os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
                try:
                    walk(child, rel + "/")
                finally:
                    os.close(child)
                continue
            if not stat.S_ISREG(mode):
                raise ValueError("Unexpected entry in save copy")
            fd = os.open(
                name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent
            )
            with os.fdopen(fd, "rb") as stream:
                info = os.fstat(fd)
                if not stat.S_ISREG(info.st_mode):
                    raise ValueError("Unexpected save type")
                kind = rel if rel == "Settings/Settings.json" else Path(name).suffix
                if kind in (".d2s", ".d2i", "Settings/Settings.json"):
                    if not info.st_size:
                        raise ValueError("Empty save or settings file")
                    required.discard(kind)
                hashes[rel] = hashlib.file_digest(stream, "sha256").hexdigest()

    try:
        directory = os.open(root, os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            walk(directory, "")
        finally:
            os.close(directory)
    except OSError:
        raise ValueError("Cannot read complete save copy") from None
    if required:
        raise ValueError("Need a character, shared stash and settings")
    return hashes


def assert_preserved(before: dict[str, str], after: dict[str, str]) -> None:
    if not before or before != after:
        raise ValueError("Save contents or paths changed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("current", type=Path)
    args = parser.parse_args()
    try:
        if args.baseline.samefile(args.current):
            raise ValueError("Use independent copies")
        original = snapshot(args.baseline)
        assert_preserved(original, snapshot(args.current))
    except (OSError, ValueError) as exc:
        parser.exit(
            1,
            f"【红】 {exc if isinstance(exc, ValueError) else 'Cannot access save copies'}\n",
        )
    print(f"Preserved {len(original)} files")
