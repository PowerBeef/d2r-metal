"""Check a Mac release against the game and launcher required by the previous release."""

import argparse
import hashlib
import json
import re
import tarfile
from pathlib import Path, PurePosixPath


def number(value, minimum=1):
    if type(value) is not int or value < minimum:
        raise ValueError("Invalid build number")
    return value


def product(value):
    match = re.fullmatch(r"([0-9]+)\.([0-9]+)\.([0-9]+)-r([1-9][0-9]*)", str(value))
    if not match:
        raise ValueError(
            "Invalid product, expected a game build and a positive revision"
        )
    major, minor, patch, revision = map(int, match.groups())
    return (major, minor, patch), revision


def minimum_launcher(previous, new_product, build):
    """On a game change, older launchers must update before installing the game."""
    if not isinstance(previous, dict) or not isinstance(previous.get("launcher"), dict):
        raise ValueError("Missing previous release or launcher")  # noqa: TRY004 - malformed JSON record
    if number(build) <= number(previous.get("build")):
        raise ValueError("Build must advance")
    old_game, old_revision = product(previous.get("product"))
    game, revision = product(new_product)
    if (
        game < old_game
        or revision < old_revision
        or (game != old_game and revision == old_revision)
    ):
        raise ValueError(
            "Product must move forward and a new game requires a new revision"
        )
    old_minimum = number(previous["launcher"].get("min_build"), 0)
    if old_minimum > previous["build"]:
        raise ValueError("Invalid previous minimum launcher build")
    return build if game != old_game else old_minimum


def check_upgrade_manifest(previous, candidate):
    if not isinstance(candidate, dict):
        raise ValueError("Missing candidate release")  # noqa: TRY004 - malformed JSON record
    build = number(candidate.get("build"))
    minimum = minimum_launcher(previous, candidate.get("product"), build)
    version = candidate.get("version")
    if not isinstance(version, str) or not re.fullmatch(
        r"[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.]+)?", version
    ):
        raise ValueError("Invalid release version")
    # Runtime folders are keyed by version and most Mac volumes ignore case.
    if version.casefold() == str(previous.get("version")).casefold():
        raise ValueError(
            "Use a new runtime version to preserve the previous installation"
        )
    for name in ("launcher", "runtime"):
        asset = candidate.get(name)
        if not isinstance(asset, dict) or asset.get("version") != version:
            raise ValueError(f"Missing or mismatched {name} version")
    launcher = candidate["launcher"]
    if number(launcher.get("build")) != build:
        raise ValueError("Launcher build must match the release")
    if not minimum <= number(launcher.get("min_build"), 0) <= build:
        raise ValueError(
            f"Minimum launcher build must be between {minimum} and {build}"
        )


def check_runtime_identity(feed, embedded):
    """Compare what the launcher reads with what the packaged installer reads."""
    for manifest in (feed, embedded):
        if not isinstance(manifest, dict) or number(manifest.get("schema")) != 1:
            raise ValueError("Invalid release manifest")
    if number(feed.get("build")) != number(embedded.get("build")):
        raise ValueError("Runtime build mismatch")

    def match_strings(left, right, fields):
        for key in fields:
            value = left.get(key)
            if (
                not isinstance(value, str)
                or not value.strip()
                or value != right.get(key)
            ):
                raise ValueError(f"Missing or mismatched runtime field {key}")

    match_strings(
        feed, embedded, ("product", "commit", "version", "chain", "macos_min")
    )
    if "team_id" in feed or "team_id" in embedded:
        match_strings(feed, embedded, ("team_id",))
    # The embedded manifest precedes archiving. Asset sizes and hashes are placeholders.
    for section in ("runtime", "tools"):
        if not all(isinstance(m.get(section), dict) for m in (feed, embedded)):
            raise ValueError(f"Missing {section} asset")
        match_strings(feed[section], embedded[section], ("name", "version"))
    if feed["runtime"]["version"] != feed["version"]:
        raise ValueError("Runtime version differs from release")


def check_runtime_archive(feed, path):
    """Read the final local archive in place, without unpacking game or installer files."""
    asset = feed.get("runtime") if isinstance(feed, dict) else None
    if not isinstance(asset, dict) or asset.get("name") != path.name:
        raise ValueError("Wrong runtime archive")
    if number(asset.get("size")) != path.stat().st_size:
        raise ValueError("Runtime size mismatch")
    with path.open("rb") as stream:
        digest = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
        if digest.hexdigest() != asset.get("sha256"):
            raise ValueError("Runtime checksum mismatch")
        stream.seek(0)
        with tarfile.open(fileobj=stream, mode="r:gz") as archive:
            # Differently cased copies collide on the default Mac filesystem.
            entries = [
                m
                for m in archive
                if str(PurePosixPath(m.name)).casefold() == "manifest.json"
            ]
            if (
                len(entries) != 1
                or entries[0].name not in ("manifest.json", "./manifest.json")
                or not entries[0].isfile()
                or not 0 < entries[0].size <= 2**21
            ):
                raise ValueError("Expected one regular runtime manifest up to 2 MiB")
            manifest = archive.extractfile(entries[0])
            if manifest is None:
                raise ValueError("Cannot read runtime manifest")
            with manifest:
                check_runtime_identity(feed, json.load(manifest))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "manifest",
        type=Path,
        help="Previous release, or the new feed for --runtime-archive",
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--candidate", type=Path)
    mode.add_argument("--runtime-archive", type=Path)
    mode.add_argument("--minimum", nargs=2, metavar=("PRODUCT", "BUILD"))
    args = parser.parse_args()
    try:
        manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
        if args.runtime_archive:
            check_runtime_archive(manifest, args.runtime_archive)
            print("Runtime identity OK")
        elif args.minimum:
            name, build = args.minimum
            print(minimum_launcher(manifest, name, int(build)))
        else:
            check_upgrade_manifest(
                manifest, json.loads(args.candidate.read_text(encoding="utf-8"))
            )
            print("Upgrade manifest OK")
    except (OSError, ValueError, tarfile.TarError, EOFError) as exc:
        parser.exit(1, f"【红】 {exc}\n")


if __name__ == "__main__":
    main()
