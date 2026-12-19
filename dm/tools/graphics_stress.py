"""Build and judge the foreground graphics workload on isolated Mac and iOS QA fixtures."""

import argparse
import json
import math
import re
import time
from pathlib import Path

import shown

# Area, active monster records (including NPCs), point lights, unit lights.
# The game exposes counters for the area, not a count of visible opponents.
LOADS = {"den": (8, 14, 6, 2), "chaos": (108, 80, 20, 48), "throne": (131, 70, 15, 0)}
TEMPLATE = Path(__file__).resolve().parents[1] / "verify/bench/graphics_stress.scn"
THERMAL = re.compile(r"(?:温控档位 |温控 |前端：过热 |thermal pressure )(?:[0-3] → )?([0-3])\b")
DIAG = re.compile(r"\[诊断\] 第 (\d+) 秒 .*?帧率 ([0-9.]+) .*?温控 ([0-3])\b")
POWER = re.compile(r"亮度 ([0-9.]+) 电量 (\d+)% (\S+) 低电量模式 (\S+)")
BATTERY_STATE = {"充电中": "charging", "已充满": "full", "未充电": "unplugged"}
MAX_GAP = 35  # The phone reports every 10 seconds, even at steady state.


def graphics_inputs(env, metal=None):
    """Identify comparison runs without copying environment values or private paths."""
    prefixes = (
        "DM_RT",
        "DM_3D_",
        "DM_FG",
        "DM_MFX",
        "DM_ENV_",
        "DM_SHADOW",
        "DM_THERMAL",
        "DM_TEST_LOAD",
        "DM_GAME_RES",
        "DM_TEST_SCREEN",
        "DM_TEST_DRAWABLE",
        "DM_TEST_PRODUCT",
        "DM_TEST_RAM",
        "DM_TEST_GPU",
        "DM_UPSCALE",
        "DM_ANISO",
        "DM_FPS",
        "DM_DRS",
        "DM_TEST_PIC",
        "DM_METAL",
        "DM_FRAME_REC",
    )
    return {
        "overrides": sorted(k for k in env if k.startswith(prefixes)),
        "brightness_override": "DM_BRIGHTNESS" in env,
        "first_boot": env.get("DM_TEST_VIDEO_FIRSTBOOT") == "1",
        "audio": env.get("DM_AUDIO") == "1",
        "validation": metal,
    }


class ThermalGuard:
    """Read complete log lines once, before each short test step."""

    def __init__(self):
        self.offset = 0
        self.last = None

    def check(self, path, require_sample, now=None):
        now = time.monotonic() if now is None else now
        if path.is_file():
            with path.open("rb") as log:
                if log.seek(0, 2) < self.offset:
                    raise ValueError("device log truncated during test")
                log.seek(self.offset)
                for line in log:
                    if not line.endswith(b"\n"):
                        break
                    self.offset += len(line)
                    text = line.decode(errors="replace")
                    state = THERMAL.search(text)
                    if state:
                        self.last = now
                        if int(state[1]) >= 2:
                            raise ValueError("serious or critical thermal state, stopping QA")
                    if text.startswith("[dm] EV "):
                        event = json.loads(text[8:])
                        if event.get("ev") == "app" and event.get("state") in (
                            "background",
                            "resign",
                            "inactive",
                        ):
                            raise ValueError("lost foreground, stopping device stress test")
        if self.last is None:
            if require_sample:
                raise ValueError("missing iOS thermal state")
        elif now - self.last > MAX_GAP:
            raise ValueError("stale iOS thermal state")


def soak(rounds):
    """Repeat motion within each scene. Load and spawn just once per area."""
    if not 2 <= rounds <= 80:
        raise ValueError("choose 2 to 80 rounds per area")
    lines = TEMPLATE.read_text().splitlines()
    for area in LOADS:
        idx = lines.index(f"mark {area}")
        stop = next(i for i in range(idx + 1, len(lines)) if lines[i].startswith("mark "))
        steps = lines[idx + 1 : stop]
        repeated = []
        for i in range(rounds):
            repeated.append(f"mark {area}_{i:03d}")
            repeated.extend(steps)
        lines[idx:stop] = repeated
    lines[lines.index("name graphics_stress")] = "name graphics_soak"
    lines[lines.index("timeout 270")] = f"timeout {270 + 65 * rounds}"
    return "\n".join(lines) + "\n"


def windows(marks, name):
    """Only steady windows are scored. Area transitions remain in the raw traces."""
    if name == "graphics_soak":
        rounds, extra = divmod(len(marks) - 3, 3)
        if extra or not 2 <= rounds <= 80:
            raise ValueError("incomplete soak route")
    else:
        rounds = 1
    labels = []
    intervals = []
    for area, end in zip(LOADS, ("travel_chaos", "travel_throne", "end"), strict=True):
        for i in range(rounds):
            label = area if rounds == 1 else f"{area}_{i:03d}"
            intervals.append((area, label, len(labels)))
            labels.append(label)
        labels.append(end)
    if labels != [label for label, _ in marks]:
        raise ValueError("wrong scene sequence or missing stress markers")
    return [(area, label, marks[i][1], marks[i + 1][1]) for area, label, i in intervals]


def load_sample(sample, area):
    """Check actual load at both ends of a window, including missed QA events."""
    fields = ("area", "monsters", "lights_point", "lights_unit")
    values = tuple(sample[k] for k in fields)
    if (
        sample["ok"] is not True
        or sample["in_game"] is not True
        or sample["paused"] is not False
        or sample["dead"] is not False
        or sample["hp"] <= 0
        or sample["ev_dropped"] != 0
        or not all(type(n) is int for n in values)
        or values[0] != LOADS[area][0]
        or any(a < b for a, b in zip(values[1:], LOADS[area][1:], strict=True))
    ):
        raise ValueError(f"{area} does not meet the workload requirements")
    return dict(zip(fields, values, strict=True))


def thermal_summary(path, *, partial=False):
    """Keep power conditions for every sample, even on a run stopped by the guard."""
    states, readings = [], []
    power = []
    with path.open(errors="replace") as stream:
        for line in stream:
            if not line.endswith("\n"):
                if partial:
                    break
                raise ValueError("incomplete phone log")
            if match := THERMAL.search(line):
                states.append(int(match[1]))
            if not (diag := DIAG.search(line)):
                continue
            readings.append((int(diag[1]), float(diag[2]), int(diag[3])))
            if charge := POWER.search(line):
                brightness, battery = float(charge[1]), int(charge[2])
                if not 0 <= brightness <= 1 or not 0 <= battery <= 100:
                    raise ValueError("invalid phone brightness or battery reading")
                if charge[4] not in ("开", "关"):
                    continue  # An unreadable Low Power Mode flag makes this sample incomplete.
                status = BATTERY_STATE.get(charge[3], "unknown")
                power.append(
                    {
                        "brightness": brightness,
                        "battery_pct": battery,
                        "battery_state": status,
                        "charging": status == "charging",
                        "low_power": charge[4] == "开",
                    }
                )
    if not states or (not partial and (not readings or max(states) >= 2)):
        raise ValueError("missing or unsafe iOS thermal evidence")
    previous = 0
    for second, fps, _ in readings:
        if not (0 < second - previous <= MAX_GAP and math.isfinite(fps) and fps > 0):
            raise ValueError("stale or invalid iOS diagnostics")
        previous = second
    brightness = [v["brightness"] for v in power]
    return {
        "start": states[0],
        "peak": max(states),
        "end": states[-1],
        "first_fair_s": next((t for t, _, level in readings if level == 1), None),
        "samples": len(readings),
        "last_sample_s": previous,
        "fair_samples": sum(level == 1 for _, _, level in readings),
        "initial_power": power[0] if power else None,
        "final_power": power[-1] if power else None,
        "power_samples": len(power),
        "brightness_min": min(brightness, default=None),
        "brightness_max": max(brightness, default=None),
        "low_power_samples": sum(v["low_power"] for v in power),
        "charging_samples": sum(v["charging"] for v in power),
        "battery_states": sorted({v["battery_state"] for v in power}),
    }


def diagnostics(path, device):
    snapshots = {}
    graphics = {"picture": None, "scale3d": [], "temporal": [], "rt_lighting": []}
    state = None
    with path.open() as stream:
        for line in stream:
            if line.startswith("[dm] EV "):
                event = json.loads(line[8:])
                kind = event["ev"]
                if kind == "picture":
                    graphics["picture"] = {
                        k: event[k]
                        for k in (
                            "how",
                            "res",
                            "up",
                            "fg",
                            "envsh",
                            "shq",
                            "envd",
                            "rt",
                            "osz",
                        )
                    }
                elif kind == "mfx" and event["op"] == "fail":
                    raise ValueError("MetalFX failed during stress test")
                elif kind == "mfx" and event["who"] == "temporal" and event["op"] == "build":
                    graphics["temporal"].append({k: event[k] for k in ("t", "iw", "ih", "ow", "oh")})
                elif kind == "scale3d":
                    graphics[kind].append({k: event[k] for k in ("t", "pct", "tw", "th", "ow", "oh")})
                elif kind == "rt_lighting":
                    graphics[kind].append(
                        {
                            k: event[k]
                            for k in (
                                "t",
                                "level",
                                "ao",
                                "characters",
                                "local",
                                "reflections",
                                "width",
                                "height",
                            )
                        }
                    )
            if line.startswith("[dm] RE "):
                answer = json.loads(line[8:])
                if answer["cmd"] == "state":
                    state = answer
                elif answer["cmd"] == "mark":
                    if state is None or not answer["ok"] or answer["frame"] in snapshots:
                        raise ValueError("missing or ambiguous state immediately before mark")
                    snapshots[answer["frame"]] = state
                    state = None
    if not graphics["temporal"] or not graphics["picture"] or not graphics["scale3d"]:
        raise ValueError("missing picture, render size or MetalFX temporal build evidence")
    return snapshots, thermal_summary(path) if device else None, graphics


def encoder_evidence(path):
    """Asynchronous pipeline creation alone does not prove it ran on a scene."""
    jitter = fallback = load = False
    sustained = None
    display = {}
    with path.open(errors="replace") as log:
        for line in log:
            if "temporal scaler: camera jitter seen (frame " in line:
                jitter = True
            if "temporal scaler: content " in line and "using spatial" in line:
                fallback = True
            if "DM_TEST_LOAD: GPU load " in line:
                load = True
            if "持续执行档：" in line:
                sustained = "持续执行档：1" in line
            if match := re.search(r"DM_TEST_(SCREEN|DRAWABLE)_PX: .*?([0-9]+)x([0-9]+) px", line):
                display[match[1].lower()] = [int(match[2]), int(match[3])]
    return {
        "camera_jitter": jitter,
        "outside_scaler_range": fallback,
        "gpu_probe": load,
        "sustained_profile": sustained,
        "display_override_px": display,
    }


def counters(path, lo, hi):
    data = {key: {} for key in ("@gpu_ms", "@frame_ms", "@draws")}
    with path.open() as stream:
        for line in stream:
            fields = line.rstrip("\n").split("\t")
            if len(fields) < 2 or fields[1] not in data:
                continue
            n = int(fields[0])
            if lo <= n < hi:
                if len(fields) != 3 or not line.endswith("\n"):
                    raise ValueError("incomplete GPU counter row")
                rows = data[fields[1]]
                value = float(fields[2])
                if not math.isfinite(value) or value < 0 or n in rows:
                    raise ValueError(f"invalid {fields[1]} reading at frame {n}")
                rows[n] = value
    return data


def percentiles(rows, *, allow_zero=False):
    ordered = sorted(rows)
    if not ordered or ordered[0] < 0 or (not allow_zero and ordered[0] == 0):
        raise ValueError("empty or zero workload sample")
    return {f"p{i}": ordered[math.ceil(i * len(rows) / 100) - 1] for i in (50, 95, 99)}


def issues(summary, gpu95, hz):
    """Conservative screening for one window. Never certify a device from one run."""
    problems = []
    if summary["fps"] < 0.985 * hz or (summary["displayed_real_fps"] or 0) < 0.985 * hz / 2:
        problems.append("below cadence")
    if summary["discarded_real"] or summary["discarded_generated"]:
        problems.append("discarded frames")
    if summary["late"] > 0.005 * (summary["displayed"] - 1) or summary["p99_ms"] > 1500 / hz:
        problems.append("uneven pacing")
    if gpu95 > 0.85 * 2000 / hz:
        problems.append("low GPU headroom")
    return problems


def area_trends(scores, presentations, hz):
    """Compare each scene with itself. Avoid interpreting scene changes as thermal drift."""
    trends = {}
    for area in LOADS:
        windows = [s for s in scores.values() if s["area"] == area]
        timing = [w["timing"] for w in windows]
        # Consecutive rounds have no loading break. Check tickets and the gap
        # from each round's last callback to the next round's first callback.
        rows = presentations[area]
        whole = shown.summarize(rows, hz)
        times = [timestamp for _, _, timestamp in rows if timestamp]
        gpu95 = max(w["gpu_ms"]["p95"] for w in windows)
        trends[area] = {
            "windows": len(windows),
            "seconds": round(times[-1] - times[0], 3),
            "continuous": whole,
            "issues": issues(whole, gpu95, hz),
            "first_fps": timing[0]["fps"],
            "last_fps": timing[-1]["fps"],
            "min_fps": min(t["fps"] for t in timing),
            "min_real_fps": min(t["displayed_real_fps"] or 0 for t in timing),
            "late": whole["late"],
            "discarded": whole["discarded"],
            "max_gpu_p95_ms": gpu95,
            "cadence_reviews": sum(bool(set(w["issues"]) - {"low GPU headroom"}) for w in windows),
            "headroom_reviews": sum("low GPU headroom" in w["issues"] for w in windows),
        }
    return trends


def report(folder, hz=60, *, trace=None, gpu=None):
    """Verify paired callbacks and the actual workload over every measured frame."""
    result = json.loads((folder / "result.json").read_text())
    if result["backend"] not in ("mac-app", "device"):
        raise ValueError("expected a Mac app or a physical phone")
    marks = shown.marked_events(folder, ("graphics_stress", "graphics_soak"))
    intervals = windows(marks, result["name"])
    snapshots, thermal, graphics = diagnostics(folder / "port.log", result["backend"] == "device")
    encoder = encoder_evidence(folder / ("port.log" if thermal else "support/Logs/host.log"))
    if not encoder["camera_jitter"]:
        raise ValueError("no camera jitter confirmed by the temporal encoder")
    display = encoder["display_override_px"]
    overrides = (result.get("graphics_inputs") or {}).get("overrides", [])
    if display or {"DM_TEST_SCREEN_PX", "DM_TEST_DRAWABLE_PX"}.intersection(overrides):
        if not display.get("screen") or display.get("drawable") != display["screen"]:
            raise ValueError("missing or mismatched simulated display and drawable")
    graphics.update(encoder)
    if thermal and result["elapsed_s"] - thermal["last_sample_s"] > MAX_GAP:
        raise ValueError("missing final iOS diagnostics")
    lo, hi = marks[0][1], marks[-1][1]
    data = counters(gpu or folder / "nvn.tsv", lo, hi)
    samples = shown.trace_samples(trace or folder / "pace.shown", lo, hi)
    groups = {}
    for sample in samples:
        groups.setdefault(sample[3], []).append(sample)
    scores = {}
    presentations = {area: [] for area in LOADS}
    for area, name, first, end in intervals:
        before = load_sample(snapshots[first], area)
        after = load_sample(snapshots[end], area)
        frames = range(first, end)
        rows = [s for frame in frames for s in groups.get(frame, ())]
        pairs = shown.validate_trace(rows, first, end)
        presentations[area].extend(pairs)
        summary = shown.summarize(pairs, hz)
        if not summary["displayed_pairs"]:
            raise ValueError(f"{name} has no complete displayed pair")
        times = [timestamp for _, _, timestamp in pairs if timestamp]
        if times[-1] - times[0] < 10:
            raise ValueError(f"{name} has less than 10 s of steady play")
        stats = {k[1:]: percentiles([v[n] for n in frames], allow_zero=k == "@draws") for k, v in data.items()}
        zero_draws = sum(data["@draws"][n] == 0 for n in frames)
        reasons = issues(summary, stats["gpu_ms"]["p95"], hz)
        if zero_draws:
            reasons.append("zero draw count")
        scores[name] = {
            "area": area,
            "start": before,
            "end": after,
            "first_frame": first,
            "source_frames": len(frames),
            "seconds": round(times[-1] - times[0], 3),
            "timing": summary,
            **stats,
            "issues": reasons,
            "zero_draw_frames": zero_draws,
        }
    concerns = []
    if thermal:
        if thermal["power_samples"] != thermal["samples"]:
            concerns.append("missing phone power readings")
        elif thermal["brightness_max"] - thermal["brightness_min"] > 0.025:
            concerns.append("phone brightness changed during measurement")
        # A full phone on USB and an unplugged phone both report zero charging samples.
        states = thermal["battery_states"]
        if "unknown" in states or len(states) > 1:
            concerns.append("battery state unknown or changed during measurement")
        if thermal["low_power_samples"]:
            concerns.append("low power mode during measurement")
    if graphics["outside_scaler_range"]:
        concerns.append("spatial fallback outside temporal scaler limits")
    if graphics["picture"]["rt"] and not graphics["rt_lighting"]:
        concerns.append("selected RT without confirmed lighting")
    areas = area_trends(scores, presentations, hz)
    review = concerns or any(w["issues"] for w in scores.values()) or any(a["issues"] for a in areas.values())
    return {
        "backend": result["backend"],
        "refresh_hz": hz,
        "thermal": thermal,
        "graphics": graphics,
        "inputs": result.get("graphics_inputs"),
        "areas": areas,
        "issues": concerns,
        "steady_seconds": round(sum(a["seconds"] for a in areas.values()), 3),
        "windows": scores,
        "screen": "review" if review else "within budget",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    make = commands.add_parser("soak", help="write a longer .scn to stdout")
    make.add_argument("--rounds", type=int, required=True)
    status = commands.add_parser("thermal", help="inspect live or interrupted iOS readings without a verdict")
    status.add_argument("folder", type=Path)
    read = commands.add_parser("report", help="score a finished, isolated run")
    read.add_argument("folder", type=Path)
    read.add_argument("--hz", type=int, default=60)
    read.add_argument("--trace", type=Path, help="device .shown file")
    read.add_argument("--gpu", type=Path, help="device NVN counter log")
    args = parser.parse_args()
    try:
        if args.command == "soak":
            print(soak(args.rounds), end="")
        elif args.command == "thermal":
            snapshot = thermal_summary(args.folder / "port.log", partial=True)
            print(json.dumps({"unjudged": True, "thermal": snapshot}, indent=2, allow_nan=False))
        else:
            result = report(args.folder, args.hz, trace=args.trace, gpu=args.gpu)
            print(json.dumps(result, indent=2, allow_nan=False))
            if result["screen"] == "review":
                parser.exit(1, "Outside sustained graphics budget. Inspect each window.\n")
    except (OSError, ValueError, KeyError, TypeError, OverflowError) as exc:
        parser.exit(3, f"【红】 Unjudged graphics stress run. {exc}\n")


if __name__ == "__main__":
    main()
