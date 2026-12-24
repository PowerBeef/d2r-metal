"""Measure workspace storage and manage completed QA artifacts. Reports are read-only."""

import argparse
import ctypes
import hashlib
import json
import math
import os
import re
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import time
from collections import Counter, defaultdict
from pathlib import Path

GIB = 1 << 30
RESERVE = 8 * GIB
# Incremental scratch estimates. Full extraction has its own larger setup check.
PLANS = {"build": 3, "verify": 1, "audio": 1, "package": 8, "rehearsal": 12}
PROTECTED = {"re", "re_tables", "decomp", "decompilation", ".git", ".keep", "symbols"}
PROTECTED_EXT = (".gputrace", ".trace", ".gpucapture", ".nvncap", ".dsym", ".gpr", ".rep", ".g64")


def protected_name(name):
    return (name.lower() in PROTECTED or name.lower().endswith(PROTECTED_EXT)
            or name.lower().startswith("decomp"))


def protected_tree(folder, *, launcher=False):
    """Fail closed on incomplete inventories. Never follow a redirected directory."""
    def fail(exc):
        raise exc

    p = Path(folder).absolute()
    if not p.is_dir() or p != p.resolve() or any(protected_name(part) for part in p.parts):
        return True
    device = p.stat().st_dev
    for parent, dirs, files in os.walk(p, onerror=fail):
        for name in dirs + files:
            # A disposable install contains the Python standard library's regular expression package.
            if launcher and name == "re" and re.fullmatch(r"python3\.\d+", Path(parent).name):
                continue
            if protected_name(name):
                return True
        for name in dirs:
            child = Path(parent) / name
            if launcher and child.is_symlink():
                continue  # rmtree unlinks a framework alias without descending into its target.
            if child.is_symlink() or child.stat().st_dev != device:
                return True
    return False


def successful(result):
    if result.is_symlink() or not result.is_file():
        return False
    state = json.loads(result.read_bytes())
    return (isinstance(state, dict) and state.get("verdict") == "OK"
            and not state.get("disturbed") and not state.get("failed"))


def compress_recording(root, path):
    """Archive one finished frame recording. Require a verified lossless round trip before unlinking."""
    try:
        from compression import zstd
    except ImportError as exc:
        raise ValueError("Use the project's Python 3.14 environment for recording compression") from exc
    try:
        return _compress(root, path, zstd)
    except (EOFError, zstd.ZstdError) as exc:
        raise ValueError("Recording compression failed") from exc


def _compress(root, path, zstd):

    raw = Path(path).expanduser().absolute()
    run = Path(root).expanduser().absolute() / "run"
    index = raw.with_suffix(".tsv")
    result = raw.parent / "result.json"
    archive = raw.with_suffix(".raw.zst")
    if (raw.suffix != ".raw" or not raw.is_relative_to(run) or raw != raw.resolve()
            or any(protected_name(s) for s in raw.parts)
            or any(not p.is_file() or p.is_symlink() for p in (raw, index, result))
            or raw.stat().st_nlink != 1 or os.path.lexists(archive)
            or any(os.path.lexists(p / ".keep") for p in raw.parents if p.is_relative_to(run))
            or protected_tree(raw.parent)):
        raise ValueError("Choose a completed, unpinned QA recording under this workspace's run directory")
    if not successful(result):
        raise ValueError("Keep failed, incomplete and disturbed captures intact")
    metadata = [(p, p.stat().st_ctime_ns) for p in (index, result)]
    before = raw.stat()
    with index.open() as f:
        header = re.fullmatch(r"# w (\d+) h (\d+) format \d+\n", f.readline())
        if not header or f.readline() != "index\tticket\tframe\tkind\ttarget_s\n":
            raise ValueError("Missing frame index")
        frames = sum(1 for _ in f)
    if not frames or not before.st_size or before.st_size != frames * int(header[1]) * int(header[2]) * 4:
        raise ValueError("Frame count and recording size disagree")
    preflight(raw.parent, before.st_size)
    with tempfile.NamedTemporaryFile(dir=raw.parent, prefix=".record-") as tmp:
        with raw.open("rb") as src, zstd.open(tmp, "wb", level=3) as out:
            shutil.copyfileobj(src, out, 1 << 20)
        tmp.flush()
        os.fsync(tmp.fileno())
        if tmp.tell() >= before.st_size:
            raise ValueError("Compression would not save space")
        with raw.open("rb") as src, zstd.open(tmp.name, "rb") as restored:
            digest = hashlib.file_digest(src, "sha256").hexdigest()
            if digest != hashlib.file_digest(restored, "sha256").hexdigest():
                raise ValueError("Compressed recording did not verify")
        if protected_tree(raw.parent) or any(p.lstat().st_ctime_ns != old for p, old in metadata):
            raise ValueError("Recording metadata or protection changed during compression")
        os.link(tmp.name, archive)  # Atomic publication, never overwrite an existing archive.
        current = raw.lstat()
        if (not os.path.samestat(before, current) or current.st_mtime_ns != before.st_mtime_ns
                or current.st_ctime_ns != before.st_ctime_ns or current.st_size != before.st_size or current.st_nlink != 1
                or not os.path.samestat(archive.lstat(), os.fstat(tmp.fileno()))):
            raise ValueError("Recording changed during compression, retained both files")
        raw.unlink()
    return {"archive": str(archive), "sha256": digest, "bytes_saved": before.st_size - archive.stat().st_size}


MARKER = ".qa-disposable.json"
RUN_NAMES = {
    "scenario": r".+_\d{8}_\d{6}_\d+",
    "bench": r".+_\d{8}_\d{6}",
    "mac": r"\d{8}-\d{6}-mac-(enter|menus|repair|check)-[a-z0-9_]+",
}
BENCH_RESULTS = ("bench.json", "ab.json", "headroom.json", "why.json", "regress.json")


def eligible_run(run):
    area = run.parent
    pattern = RUN_NAMES.get(area.name)
    if (not pattern or not re.fullmatch(pattern, run.name) or area.parent.name != "run"
            or os.path.lexists(area / ".keep") or os.path.lexists(area.parent / ".keep")
            or protected_tree(run) or (area / "latest").resolve().is_relative_to(run)):
        return False
    if area.name == "bench":
        results = [run / name for name in BENCH_RESULTS if (run / name).exists()]
        return len(results) == 1 and successful(results[0])
    return successful((run / "result" if area.name == "mac" else run) / "result.json")


def disposable_files(run):
    """Enumerate from disk, never use paths read from a manifest as deletion targets."""
    if run.parent.name == "bench":
        folders = [run] + [p for p in run.iterdir() if p.is_dir() and re.fullmatch(r"[rn]\d+|\d+[AB]", p.name)]
    else:
        folders = [run / "result" if run.parent.name == "mac" else run]
    files = {}
    for folder in folders:
        for p in folder.iterdir():
            if p.suffix != ".png" and not (run.parent.name == "bench" and p.name in ("frames.tsv", "nvn.tsv")):
                continue
            if p.suffix == ".tsv" and any(os.path.lexists(p.with_suffix(ext)) for ext in (".raw", ".raw.zst")):
                continue
            st = p.lstat()
            if stat.S_ISREG(st.st_mode) and st.st_nlink == 1:
                files[str(p.relative_to(run))] = [st.st_size, st.st_ino, st.st_mtime_ns, st.st_ctime_ns]
    return files


def expire_runs(area, *, budget=GIB, days=7):
    """Keep the latest two managed runs, then fill the remaining budget newest first."""
    cutoff = time.time() - days * 86400
    markers = []
    for run in area.iterdir():
        if not re.fullmatch(RUN_NAMES[area.name], run.name) or run.is_symlink() or not run.is_dir():
            continue
        marker = run / MARKER
        if marker.is_file() and not marker.is_symlink():
            markers.append((marker.stat().st_mtime_ns, run))
    count = removed = 0
    for stamp, run in sorted(markers, reverse=True):
        marker = run / MARKER
        try:
            if not eligible_run(run):
                continue
            files = disposable_files(run)
            if files != json.loads(marker.read_bytes()):
                continue  # Edited or augmented evidence is no longer disposable.
            size = sum(info[0] for info in files.values())
            if count < 2 or (stamp >= cutoff * 1e9 and size <= budget):
                count += 1
                budget -= size
                continue
            if eligible_run(run) and files == disposable_files(run):
                for rel in files:
                    (run / rel).unlink()
                marker.unlink()
                removed += size
        except (OSError, ValueError, RuntimeError) as exc:
            print(f"QA retention skipped {run} ({exc})", file=sys.stderr)
    return removed


def finish_run(root, folder, *, keep=False):
    """Opt in only a completed, default-output run. Storage errors cannot turn a test failure green."""
    run = Path(folder).absolute()
    try:
        if run.parent.parent != Path(root).absolute() / "run" or run != run.resolve() or not run.is_dir():
            return
        if keep:
            if not os.path.lexists(run / ".keep"):
                (run / ".keep").touch(exist_ok=False)
            return
        if not eligible_run(run):
            return
        if run.parent.name == "scenario":
            for raw in run.glob("*.raw"):
                if raw.is_file() and not raw.is_symlink() and raw.stat().st_size >= 64 << 20:
                    print("QA archive", json.dumps(compress_recording(root, raw)), file=sys.stderr)
        files = disposable_files(run)
        if files:
            with (run / MARKER).open("x") as out:
                json.dump(files, out)
        removed = expire_runs(run.parent)
        if removed:
            print(f"QA retention expired {removed} bytes of old screenshots and samples", file=sys.stderr)
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"QA retention incomplete for {run} ({exc})", file=sys.stderr)


def finish_mac(root, mode, since):
    """Do not infer ownership when more than one Mac run could belong to this command."""
    area = root / "run/mac"
    matches = []
    for p in area.iterdir():
        if re.fullmatch(RUN_NAMES["mac"], p.name) and f"-{mode}-" in p.name:
            st = p.lstat()
            if getattr(st, "st_birthtime", st.st_ctime) >= int(since):
                matches.append(p)
    if len(matches) == 1:
        run = matches[0]
        config = run / "config.json"
        if run == run.resolve() and config.is_file() and not config.is_symlink():
            meta = json.loads(config.read_bytes())
            if isinstance(meta, dict) and meta.get("mode") == mode:
                finish_run(root, run)


def preflight(path, planned):
    """Check the destination volume without creating the destination or walking its tree."""
    folder = Path(path).expanduser().resolve()
    while not folder.exists():
        if folder == folder.parent:
            raise OSError("No accessible destination")
        folder = folder.parent
    if not folder.is_dir() or planned <= 0:
        raise ValueError("Choose a directory and a positive storage estimate")
    free = shutil.disk_usage(folder).free
    if free < planned + RESERVE:
        raise ValueError(f"Only {free/GIB:.2f} GiB free at {folder}. Need {planned/GIB:.2f} GiB "
                         f"plus {RESERVE/GIB:.0f} GiB reserve. Run dm/verify/dev.sh storage")
    return free


def check_recording(env, cwd):
    """Estimate uncompressed Mac recorder output, including one extra present at the boundary."""
    spec = env.get("DM_FRAME_REC")
    if not spec:
        return
    try:
        start, duration, prefix = spec.split(":", 2)
        seconds = float(duration)
        if not (0 <= float(start) < math.inf and 0 < seconds < math.inf):
            raise ValueError
        if ":" in prefix:
            prefix, crop = prefix.rsplit(":", 1)
            x, y, width, height = map(int, crop.split(","))
            if min(x, y) < 0:
                raise ValueError
        else:
            size = re.fullmatch(r"(\d+)[xX](\d+)", env.get("DM_GAME_RES", ""))
            width, height = map(int, size.groups()) if size else (3840, 2160)
        if min(width, height) <= 0 or not prefix:
            raise ValueError
        rate = {"30": 30, "60": 60}.get(env.get("DM_FPS"), 120)
        frames = math.ceil(seconds * rate) + 1
    except (ValueError, OverflowError) as exc:
        raise ValueError("Invalid DM_FRAME_REC recording window or rectangle") from exc
    output = Path(cwd) / prefix
    planned = width * height * 4 * frames
    preflight(output.parent, planned)
    if env.get("DM_QA_LARGE_CAPTURE") == "1":
        return
    area = output.parent.parent
    retained = 0
    if area.parts[-2:] == ("run", "scenario") and area.is_dir():
        for previous in area.iterdir():
            if previous.is_symlink() or not previous.is_dir():
                continue
            for clip in previous.glob("*.raw*"):
                if clip.name.endswith((".raw", ".raw.zst")) and not clip.is_symlink() and clip.is_file():
                    retained += clip.stat().st_size
    if retained + planned > 5 * GIB:
        raise ValueError(f"Recording estimate {planned/GIB:.2f} GiB plus {retained/GIB:.2f} GiB retained exceeds "
                         "5 GiB. Review captures, crop, or set DM_QA_LARGE_CAPTURE=1 for a planned capture")


def finish_launcher_run(run, register, keep):
    """Unregister only disposable launcher fixtures. Park retained bundles after shutdown."""
    run = Path(run).absolute()
    layouts = {
        "launcher_update": ("root/Game.noindex", "root/build/previous.noindex", "Apps.noindex"),
        "launcher_selfupdate": ("Apps.noindex", "ref.noindex", "root/build/launcher-previous.noindex"),
    }
    kind = run.parent.name
    if (kind not in layouts or run.parent.parent.name != "run"
            or not re.fullmatch(r"[0-9]{8}_[0-9]{6}", run.name)
            or run.resolve() != run or not run.is_dir()):
        raise ValueError(f"Invalid launcher rehearsal directory {run}")
    apps = []
    for folder in layouts[kind]:
        name = "D2R Metal.app" if kind == "launcher_update" and folder != "Apps.noindex" else "D2R Metal Launcher.app"
        app = run / folder / name
        if app.resolve() != app:
            raise ValueError(f"Redirected test app {app}")
        if app.is_dir():
            if keep and os.path.lexists(str(app) + ".noindex"):
                raise ValueError(f"Already parked a copy of {app}")
            apps.append(app)
    if apps:
        commands = subprocess.check_output(["ps", "-A", "-ww", "-o", "comm="], text=True, timeout=10)
        if str(run) + "/" in commands:
            raise ValueError(f"Test process still running under {run}")
    for app in apps:
        # A never-opened reference copy can return an error because it was never registered.
        subprocess.run([register, "-u", str(app)], capture_output=True, timeout=15)
        if keep:
            app.rename(str(app) + ".noindex")
    if not keep:
        if protected_tree(run, launcher=True):
            raise ValueError(f"Protected evidence in disposable test folder {run}")
        shutil.rmtree(run)
    if apps:
        dump = subprocess.check_output([register, "-dump"], text=True, errors="replace", timeout=30)
        paths = re.findall(r"^path:[ \t]+(.+)$", dump, re.MULTILINE)
        if not paths or any(path.startswith(str(run) + "/") for path in paths):
            raise ValueError(f"Could not verify removal of test app registrations under {run}")


def rehearsal(root, name):
    """Reuse a named private candidate. Never clear a previous run or follow a redirected root."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,95}", name):
        raise ValueError("Choose a simple candidate ID such as a revision and product number")
    base = Path(root).expanduser().absolute()
    if base.is_symlink() or not base.is_dir() or base == Path(base.anchor):
        raise ValueError("Choose an existing workspace directory")
    parent = base / "run" / "candidates.noindex"
    candidate = parent / (name + ".noindex")
    roots = [candidate / kind for kind in ("clean", "upgrade")]
    for folder in [base / "run", parent, candidate, *roots]:
        if folder.is_symlink() or (folder.exists() and not folder.is_dir()):
            raise ValueError(f"Refusing redirected or invalid rehearsal path {folder}")
    marker = candidate / ".keep"
    if candidate.exists() and (marker.is_symlink() or not marker.is_file() or marker.read_text() != name):
        raise ValueError("Existing folder belongs to a different rehearsal")
    preflight(candidate, PLANS["rehearsal"] * GIB)
    if not candidate.exists() and parent.exists():
        report = scan(parent)
        apps = report["d2r_apps"]
        if report["errors"] or report["skipped_mounts"]:
            raise ValueError(f"Incomplete app inventory under {parent}")
        if len(apps) > 1 or any(Path(path).parts[-2:] != ("macapp_test", "D2R Metal.app") for path in apps):
            raise ValueError(f"Park inactive D2R apps before creating a new candidate under {parent}: {apps}")
        for old in parent.glob("*.noindex"):
            for kind in ("clean", "upgrade"):
                previous = old / kind
                if ((previous / "build/cache").is_dir() or (previous / "data").is_dir()) and not (
                        previous / ".keep").is_file():
                    raise ValueError(f"Review the previous rehearsal at {previous}. Resume it, pin rollback "
                                     "evidence with .keep in that root, or retire its rebuildable files first")
    if not candidate.exists():
        for folder in [base / "run", parent]:
            folder.mkdir(mode=0o700, exist_ok=True)
        candidate.mkdir(mode=0o700)
        marker.write_text(name)
    for folder in roots:
        folder.mkdir(mode=0o700, exist_ok=True)
    return {str(folder): "populated" if any(folder.iterdir()) else "empty" for folder in roots}


def private_reader():
    """Request only ATTR_CMNEXT_PRIVATESIZE. A missing attribute means unknown, never zero."""
    if sys.platform != "darwin":
        return lambda _path: None
    # Darwin sys/attr.h, attrlist with ATTR_CMN_RETURNED_ATTRS and the extended fork attribute.
    get = ctypes.CDLL(None).getattrlist
    get.argtypes = [ctypes.c_char_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_ulong]
    private_size = 0x08
    attrs = ctypes.create_string_buffer(struct.pack("=HH5I", 5, 0, 0x80000000, 0, 0, 0, private_size))
    result = struct.Struct("=6IQ")  # byte length, attribute_set_t, then off_t
    buf = ctypes.create_string_buffer(result.size)

    def read(path):
        if get(os.fsencode(path), attrs, buf, result.size, 0x21):  # NOFOLLOW | ATTR_CMN_EXTENDED
            return None
        length, _, _, _, _, fork, size = result.unpack(buf.raw)
        return size if length >= result.size and fork & private_size else None

    return read


def group(parts):
    """Partition the tree so the rows can be summed without double-counting parent directories."""
    offset = 2 if parts[:1] == ("versions",) else 0
    depth = 2 if parts[offset:offset + 1] == ("run",) else 1
    return "/".join(parts[:offset + depth]) or "."


def scan(root, read_private=None):
    root = Path(root).absolute()
    info = root.lstat()
    if not stat.S_ISDIR(info.st_mode) or root == Path(root.anchor):
        raise ValueError("Choose a workspace directory, not a symlink or volume root")
    read_private = read_private or private_reader()
    seen = set()
    totals = defaultdict(Counter)
    apps = Counter()
    d2r_apps = []
    errors = mounts = 0
    stack: list[tuple[str, tuple[str, ...], bool]] = [(str(root), (), False)]
    excluded = any(x.lower().endswith(".noindex") for x in root.parts)
    while stack:
        folder, parts, in_bundle = stack.pop()
        bucket = totals[group(parts)]
        try:
            with os.scandir(folder) as entries:
                for entry in entries:
                    try:
                        st = entry.stat(follow_symlinks=False)
                    except OSError:
                        errors += 1
                        continue
                    if st.st_dev != info.st_dev:
                        mounts += 1
                        continue
                    if stat.S_ISDIR(st.st_mode):
                        child = (*parts, entry.name)
                        bundle = entry.name.lower().endswith(".app")
                        if bundle and not in_bundle and entry.name.lower().startswith("d2r"):
                            d2r_apps.append(str(Path(*child)))
                        if bundle and not in_bundle and not excluded and not any(x.lower().endswith(".noindex") for x in child):
                            apps[entry.name] += 1
                        stack.append((entry.path, child, in_bundle or bundle))
                    elif stat.S_ISREG(st.st_mode):
                        if st.st_nlink > 1:
                            if st.st_ino in seen:
                                continue
                            seen.add(st.st_ino)
                        allocated = st.st_blocks * 512
                        private = read_private(entry.path) if allocated else 0
                        bucket["allocated"] += allocated
                        if private is None or not 0 <= private <= allocated:
                            bucket["unknown"] += allocated
                        else:
                            bucket["exclusive"] += private
        except OSError:
            errors += 1
    rows = [{"area": name, **{key: sizes[key] for key in ("allocated", "exclusive", "unknown")}}
            for name, sizes in totals.items() if sizes["allocated"]]
    rows.sort(key=lambda r: (-r["exclusive"], -r["allocated"], r["area"]))
    return {"free": shutil.disk_usage(root).free, "groups": rows, "apps_outside_noindex": dict(apps),
            "d2r_apps": sorted(d2r_apps), "errors": errors, "skipped_mounts": mounts}


def display(report):
    rows = report["groups"]
    print(f"Free on workspace volume  {report['free']/GIB:.2f} GiB")
    print("GiB    allocated  exclusive    unknown    area")
    for row in rows[:15]:
        print(f"      {row['allocated']/GIB:10.2f} {row['exclusive']/GIB:10.2f} {row['unknown']/GIB:10.2f}    {row['area']}")
    total = [sum(r[k] for r in rows) / GIB for k in ("allocated", "exclusive", "unknown")]
    print(f"      {total[0]:10.2f} {total[1]:10.2f} {total[2]:10.2f}    total (all groups)")
    print("Allocated includes shared copies. Exclusive excludes shared blocks. Unknown lacks APFS accounting.")
    print("These figures cannot predict space recovered by deleting a group.")
    for name, count in sorted(report["apps_outside_noindex"].items()):
        print(f"Review {count} × {name} outside .noindex")
    for path in report["d2r_apps"]:
        print(f"D2R app (including .noindex folders)  {path}")
    print(f"Skipped mounts {report['skipped_mounts']}    read errors {report['errors']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=os.environ.get("DM_ROOT") or Path.home() / "dm-work")
    parser.add_argument("--json", action="store_true", help="Include every group in a private machine-readable report")
    plan = parser.add_mutually_exclusive_group()
    plan.add_argument("--check-apps", action="store_true", help="Fail if more than one D2R app remains in the QA workspace")
    plan.add_argument("--plan", choices=PLANS, help="Check free space only, using an estimated job size")
    plan.add_argument("--gib", type=int, help="Check a custom planned output size in GiB")
    plan.add_argument("--prepare", metavar="ID", help="Create or resume separate clean and upgrade roots")
    plan.add_argument("--compress", type=Path, metavar="FILE.raw", help="Replace one QA recording with verified lossless Zstandard")
    plan.add_argument("--finish-mac", nargs=2, help=argparse.SUPPRESS)
    args = parser.parse_args()
    try:
        if args.finish_mac:
            finish_mac(args.root, *args.finish_mac)
            return 0
        if args.compress is not None:
            print(json.dumps(compress_recording(args.root, args.compress)))
            return 0
        if args.prepare is not None:
            roots = rehearsal(args.root, args.prepare)
            print(json.dumps(roots) if args.json else "\n".join(f"{v}  {k}" for k, v in roots.items()))
            return 0
        if args.plan or args.gib is not None:
            gib = PLANS[args.plan] if args.plan else args.gib
            free = preflight(args.root, gib * GIB)
            if args.json:
                print(json.dumps({"free": free, "planned": gib * GIB, "reserve": RESERVE}))
            else:
                print(f"Storage OK  {free/GIB:.2f} GiB free, {gib} GiB planned, {RESERVE/GIB:.0f} GiB reserve")
            return 0
        report = scan(args.root)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"【红】 Cannot inspect workspace ({exc})\n")
    if args.json:
        print(json.dumps(report, sort_keys=True))
    else:
        display(report)
    if args.check_apps and len(report["d2r_apps"]) > 1:
        print("【红】 Close and park inactive D2R test apps before starting another rehearsal", file=sys.stderr)
        return 1
    return 1 if report["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
