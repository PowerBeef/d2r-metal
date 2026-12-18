"""Report allocation, exclusive APFS blocks and exposed apps without modifying the workspace."""

import argparse
import ctypes
import json
import math
import os
import re
import shutil
import stat
import struct
import sys
from collections import Counter, defaultdict
from pathlib import Path

GIB = 1 << 30
RESERVE = 8 * GIB
# Incremental scratch estimates. Full extraction has its own larger setup check.
PLANS = {"build": 3, "verify": 1, "audio": 1, "package": 8, "rehearsal": 12}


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
    preflight(output.parent, width * height * 4 * frames)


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
            "errors": errors, "skipped_mounts": mounts}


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
    print(f"Skipped mounts {report['skipped_mounts']}    read errors {report['errors']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=os.environ.get("DM_ROOT") or Path.home() / "dm-work")
    parser.add_argument("--json", action="store_true", help="Include every group in a private machine-readable report")
    plan = parser.add_mutually_exclusive_group()
    plan.add_argument("--plan", choices=PLANS, help="Check free space only, using an estimated job size")
    plan.add_argument("--gib", type=int, help="Check a custom planned output size in GiB")
    plan.add_argument("--prepare", metavar="ID", help="Create or resume separate clean and upgrade roots")
    args = parser.parse_args()
    try:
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
    return 1 if report["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
