"""Save and verify private Ghidra snapshots with associated research, without replacing existing work."""

import hashlib
import json
import os
import shutil
import sys
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

SCHEMA = "dm-re/1"
FILES = (
    "names.tsv",
    "names_auto.tsv",
    "enums.tsv",
    "log/seed_names.tsv",
    "log/stamps.json",
    "log/check.json",
    "log/decomp_baseline.json",
    "log/toolchain.txt",
)
FOLDERS = ("notes", "export")
PACKED = "main.gzf"


def members(root):
    """Collect from an allowlist. Never follow links into another workspace."""
    for name in (*FILES, *FOLDERS):
        path = root / name
        if path.is_symlink() or path.parent.is_symlink():
            raise ValueError(f"Unexpected link at {name}")
        if not path.exists():
            continue
        if name in FILES:
            if not path.is_file():
                raise ValueError(f"Expected a file at {name}")
            yield path
            continue
        if not path.is_dir():
            raise ValueError(f"Expected a directory at {name}")
        # iterdir propagates read failures. A silently skipped subtree would look like a valid backup.
        pending = [path]
        while pending:
            for item in pending.pop().iterdir():
                if item.is_symlink() or not (item.is_dir() or item.is_file()):
                    raise ValueError("Use regular files for research notes and exports")
                if item.is_file():
                    yield item
                else:
                    pending.append(item)


def checksum(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inventory(root):
    packed = root / PACKED
    if packed.is_symlink() or not packed.is_file() or packed.stat().st_size == 0:
        raise ValueError("Missing or empty packed program")
    return {p.relative_to(root).as_posix(): checksum(p) for p in (packed, *members(root))}


def verify(root):
    file = root / "manifest.json"
    if file.is_symlink():
        raise ValueError("Unexpected manifest link")
    manifest = json.loads(file.read_text())
    if manifest.get("schema") != SCHEMA or inventory(root) != manifest.get("sha256"):
        raise ValueError("Snapshot contents differ from the manifest")
    return manifest


def copy_research(src, dst):
    for item in members(src):
        target = dst / item.relative_to(src)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(item, target)


def save(workspace, pack):
    """Publish the snapshot in one rename after packaging and verifying the staged files."""
    folder = workspace / "snap"
    folder.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=folder, prefix="saving-") as tmp:
        staging = Path(tmp) / "snapshot"
        staging.mkdir()
        pack(staging / PACKED)
        copy_research(workspace, staging)
        now = datetime.now(UTC)
        manifest = {"schema": SCHEMA, "created_utc": now.isoformat(), "sha256": inventory(staging)}
        (staging / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
        verify(staging)
        destination = folder / now.strftime("main-%Y%m%d-%H%M%S-%fZ")
        if destination.exists():
            raise FileExistsError(destination)
        staging.rename(destination)
    return destination


def pack_project(directory, name, target):
    import pyghidra
    from ghidra.util.task import TaskMonitor
    from jpype import JClass

    File = JClass("java.io.File")

    with closing(pyghidra.open_project(str(directory), name)) as project:
        program = project.getProjectData().getFile("/main.elf")
        if program is None:
            raise ValueError("No main.elf in this project")
        program.packFile(File(str(target)), TaskMonitor.DUMMY)


def restore_copy(snapshot, parent):
    """Open the packed program in a fresh, independent Ghidra project. Leave the working project untouched."""
    import pyghidra
    from ghidra.util.task import TaskMonitor
    from jpype import JClass

    File = JClass("java.io.File")

    manifest = verify(snapshot)
    parent.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=parent, prefix="restoring-") as tmp:
        staged = Path(tmp) / "copy"
        restored = staged / "re"
        directory = restored / "ghidra"
        directory.mkdir(parents=True)
        copy_research(snapshot, restored)
        for file in members(restored):
            if checksum(file) != manifest["sha256"][file.relative_to(restored).as_posix()]:
                raise ValueError("Restored research does not match the snapshot")
        with closing(pyghidra.open_project(str(directory), "d2r", create=True)) as project:
            root = project.getProjectData().getRootFolder()
            root.createFile("main.elf", File(str(snapshot / PACKED)), TaskMonitor.DUMMY)
            with pyghidra.program_context(project, "/main.elf") as program:
                if not program.getMemory().getSize():
                    raise ValueError("Restored project has no program data")
        destination = parent / ("copy-" + Path(tmp).name.removeprefix("restoring-"))
        if destination.exists():
            raise FileExistsError(destination)
        staged.rename(destination)
    return destination


def main(command, *args):
    workspace = Path(os.environ["DM_ROOT"]) / "re"
    if len(args) != (0 if command == "snap" else 1):
        print("Use re.sh snap, verify-snap <directory> or restore-copy <directory>", file=sys.stderr)
        return 2
    if command == "snap" and not (workspace / "ghidra/d2r.gpr").is_file():
        print("⚪ No game database to snapshot")
        return 3
    if command != "verify-snap":
        from pyghidra.launcher import HeadlessPyGhidraLauncher

        HeadlessPyGhidraLauncher().start()
    if command == "snap":
        path = save(workspace, lambda target: pack_project(workspace / "ghidra", "d2r", target))
        print("SNAP OK", path)
    elif command == "restore-copy":
        path = restore_copy(Path(args[0]), workspace / "recovered")
    else:
        path = Path(args[0])
        verify(path)
    print("RESULT " + json.dumps({"name": command, "verdict": "OK", "path": str(path)}))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(*sys.argv[1:]))
    except Exception as error:  # noqa: BLE001 - surface Java and Python failures at the CLI boundary
        print(f"【红】Checkpoint failed: {error}", file=sys.stderr)
        sys.exit(1)
