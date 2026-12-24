#!/usr/bin/env python3
# 性能基准：按固定路线（dm/verify/bench/*.scn，场景格式，mark 切段）跑 N 遍，逐帧上屏间隔（DM_FRAMES）按段出统计，写 bench.json；A/B 交替跑并做显著性判断，结论记进账本。
#   run <路线> [--backend cli|mac-app] [--reps 3] [--env K=V …] [--host 宿主可执行文件] [--out bench.json] [--cool 秒]
#   ab  <路线> [--a-env "K=V …"] [--b-env "K=V …"] [--a-host 路径] [--b-host 路径] [--reps 6] [--metric nvn_ms.p50|gpu_ms.p50|cpu_ms.p95|present.p95_ms|…] [--out ab.json]
#        A、B 按 ABBA 交替（抵消发热 / 频率漂移），每段按每遍的指标做 Mann-Whitney U（小样本精确）与 B−A 中位数差的自助法 95% 区间；
#        区间整个在 0 一侧且 p < 0.05 才算有差别；结论追加到 $DM_ROOT/run/bench/ledger.tsv
#   show <bench.json>    打印各段摘要
#   profile <路线> [--ms 4]   见下 | see below
#   每遍之前看温控（Mac：pmset -g therm；过热就等，最多 --cool 秒）与游戏模式（gamepolicyctl），都记进结果；末行 RESULT {json}
# Performance benchmark: runs a fixed route (dm/verify/bench/*.scn, scenario format, segments cut by mark) N times, reports per-segment statistics of the per-frame present intervals (DM_FRAMES), writes bench.json; A/B runs interleaved with a significance judgement, the conclusion recorded in a ledger.
#   run <route> [--backend cli|mac-app] [--reps 3] [--env K=V ...] [--host host executable] [--out bench.json] [--cool seconds]
#   ab  <route> [--a-env "K=V ..."] [--b-env "K=V ..."] [--a-host path] [--b-host path] [--reps 6] [--metric nvn_ms.p50|gpu_ms.p50|cpu_ms.p95|present.p95_ms|...] [--out ab.json]
#        A and B alternate as ABBA (cancelling thermal / clock drift); per segment, a Mann-Whitney U on the per-run metric (exact for small samples) and a bootstrap 95% interval of the B-A median difference;
#        a difference counts only when the interval lies entirely on one side of 0 and p < 0.05; the conclusion is appended to $DM_ROOT/run/bench/ledger.tsv
#   show <bench.json>    print the per-segment summary
#   headroom <route> [--steps n,n,…] [--env K=V]   one run per load of known GPU work (DM_TEST_LOAD=gpu:<n>, nvn_testload.inc): the frame's own work at full clock and the time really free, by segment
#   profile <route> [--ms 4] [--top 8] [--env K=V]   one run with every thread of the process sampled (DM_SAMPLER, dm/host/dm_sampler.c), then the reasons behind its numbers (bench_why.py): per segment,
#        what each stage takes of the frame, why each late frame was late, CPU per thread role and the hot functions; writes why.json and stacks.folded
#   baseline save [--host host] [--name N]    keeps the current host (default this tree's dm/host/dmhost) with everything it runs on as $DM_ROOT/run/bench/baseline/<N, default the rev>/:
#        host/dmhost and its tables, the rewrite output it was built against (product/) and its shader library (msl/b-<chain>/, APFS clones), meta.json; current points at it
#   regress <route> [--reps 6] [--metrics cpu_ms.p50,nvn_ms.p50,proc_cpu_ms.p50]   baseline host (A, on its own rewrite output and shader library) against the current host (B) in ABBA order,
#        each metric judged as in ab, then Holm-corrected over every segment x metric; RED only when B is significantly slower after Holm; conclusions go to the ledger.
#        Refused before any run: a baseline without that snapshot is ⚪ (exit 3); --reps too few to reach significance over the comparisons is red (exit 2, it names the --reps needed).
#        After the runs, a segment x metric that got no p (fewer than 2 runs a side with a value, e.g. present.* where the present is not measured) or a run still disturbed
#        after its redos (not_judged 'disturbed') makes it ⚪ (exit 3), never OK; a slowdown is still red.
#        gpu_ms is not in the defaults: on a fast Mac the GPU lowers its clock when it has room, so it is clock-scaled (--metrics gpu_ms.p50 still works)
#   run / ab / regress --keep: a .keep file in the result folder, so workspace_prune.py never takes it
#   {dir} in an env value (--env, --a-env, --b-env) becomes the run's own folder, e.g. DM_NVN_PASSGPU={dir}/passgpu.tsv: one file per run and variant
#   run / ab / profile / regress --picture rec|orig|rec75|phone: the picture (dm/tools/picture.py). rec uses live Recommended on mac-app and the fixed CLI reference in full screen
#        (cli: every picture key pinned + DM_TEST_FULLSCREEN_AT=1; mac-app: the test copy's own Recommended); orig is the host's own defaults, windowed.
#        --env / --a-env / --b-env win over it. The picture goes into bench.json / ab.json / regress.json and the ledger's route column (<route>@<picture>)
#   Before each run the thermal state (Mac: pmset -g therm; wait while hot, at most --cool seconds) and Game Mode (gamepolicyctl) are checked and recorded in the result; last line RESULT {json}
import argparse
import collections
import datetime
import glob
import hashlib
import itertools
import json
import math
import os
import platform
import random
import re
import shlex
import shutil
import statistics
import subprocess
import sys
import time
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import dmevents  # noqa: E402
import picture  # noqa: E402
import scenario  # noqa: E402
import workspace_storage  # noqa: E402
import workspace_prune  # noqa: E402

DM_ROOT = scenario.DM_ROOT
PRESENT = ('mean_ms', 'p50_ms', 'p95_ms', 'p99_ms', 'max_ms', 'slow_share', 'fps')
# 逐帧计时（DM_NVN_TSV 的 @ 行，hle_nvn.c）：帧间隔 / 出帧工作 / NVN 调用 / GPU / 翻译录制 / 翻译提交 / 出帧线程 CPU / 取图等待。苹果上帧率常被垂直同步钉死，这些不受刷新率量化，A/B 主要看它们
# Per-frame timing (the @ rows of DM_NVN_TSV, hle_nvn.c): frame interval / frame work / NVN calls / GPU / translation record / translation submit / frame-thread CPU / image-acquire wait. On Apple platforms the frame rate is often pinned by vsync; these are not quantized by the refresh rate, and A/B mainly looks at them
SERIES = ('frame_ms', 'work_ms', 'nvn_ms', 'gpu_ms', 'rec_ms', 'submit_ms', 'cpu_ms', 'wait_ms', 'draws', 'binds', 'cmdmem_cb',   # draws / binds / cmdmem_cb 是逐帧计数（条 / 次） | draws / binds / cmdmem_cb are per-frame counts
          'proc_cpu_ms', 'sub_cpu_ms', 'pso_new', 'lib_new', 'rt_load_mb',   # 全进程 CPU / 翻译线程提交 CPU / 本帧同步建管线数 / 建着色器库数 / 渲染目标读回量 | whole-process CPU / translation-thread submit CPU / pipelines and shader libraries built synchronously this frame / render-target load traffic
          'bindskip',   # 录制时滤掉的重复状态绑定（条 / 帧，hle_nvn.c bshadow） | repeated state binds filtered while recording (per frame, hle_nvn.c bshadow)
          'proc_mj')    # 进程耗电（mJ / 帧，内核能量账） | process energy (mJ per frame, the kernel's energy account)
STATS = ('mean', 'p50', 'p95', 'p99')
METRICS = tuple(f'present.{m}' for m in PRESENT) + tuple(f'{s}.{t}' for s in SERIES for t in STATS)
SLOW_MS = 20.8   # 超过这个算慢帧（60 Hz 下两个刷新以上，同 perf.txt 的档） | above this a frame is slow (more than two refreshes at 60 Hz, as the perf.txt buckets)
# Benchmarks run in front (DM_TEST_BGRUN=0: real activation, real full screen, real presented times). A rep the desk disturbed (scenario.disturbed: another app
# took the front, a Space switch, display sleep ...) is redone in its own slot, after cooling, up to REDO times (--redo); then the benchmark is not judged (exit 3)
REDO = 2


# ---------- 统计 | Statistics ----------
def pct(xs, q):
    if not xs: return float('nan')
    s = sorted(xs); k = (len(s) - 1) * q / 100; lo = math.floor(k); hi = math.ceil(k)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def slow_limit(v):
    """A run whose frames take two refreshes by design (frame generation's real frames, the power saver) is judged on the same slip, a frame one refresh late."""
    return SLOW_MS * 2 if pct(v, 50) > 25 else SLOW_MS


def seg_stats(ivs):
    """一段的逐帧上屏间隔 → 统计。0 = 没有读数（不算），负数 = 被系统丢弃。 | Per-frame present intervals of one segment -> statistics. 0 = no reading (ignored), negative = dropped by the system."""
    v = [x for x in ivs if x > 0]; dropped = sum(1 for x in ivs if x < 0)
    if not v: return dict(frames=0, dropped=dropped)
    mean = statistics.fmean(v)
    limit = slow_limit(v)
    return dict(frames=len(v), dropped=dropped, mean_ms=round(mean, 3), p50_ms=round(pct(v, 50), 3), p95_ms=round(pct(v, 95), 3), p99_ms=round(pct(v, 99), 3),
                max_ms=round(max(v), 3), slow_share=round(sum(x > limit for x in v) / len(v), 4), fps=round(1000 / mean, 2))


def mann_whitney(a, b):
    """双侧 Mann-Whitney U：返回 (U, p)。组合数 ≤ 20000 时对合并样本做精确置换（并列自然处理），否则正态近似（带并列校正）。 | Two-sided Mann-Whitney U: returns (U, p). Exact permutation over the pooled sample when the number of combinations is ≤ 20000 (ties handled naturally), otherwise the normal approximation (with tie correction)."""
    n1, n2 = len(a), len(b)
    if not n1 or not n2: return float('nan'), 1.0
    pooled = list(a) + list(b)
    order = sorted(range(len(pooled)), key=lambda i: pooled[i]); ranks = [0.0] * len(pooled); i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and pooled[order[j + 1]] == pooled[order[i]]: j += 1
        for k in range(i, j + 1): ranks[order[k]] = (i + j) / 2 + 1
        i = j + 1
    def u_of(idx): r = sum(ranks[k] for k in idx); return r - n1 * (n1 + 1) / 2
    u = u_of(range(n1)); mu = n1 * n2 / 2
    if math.comb(n1 + n2, n1) <= 20000:
        dev = abs(u - mu); hits = total = 0
        for idx in itertools.combinations(range(n1 + n2), n1):
            total += 1; hits += abs(u_of(idx) - mu) >= dev - 1e-9
        return u, hits / total
    ties = {}
    for x in pooled: ties[x] = ties.get(x, 0) + 1
    n = n1 + n2; var = n1 * n2 / 12 * ((n + 1) - sum(t ** 3 - t for t in ties.values()) / (n * (n - 1)))
    if var <= 0: return u, 1.0
    z = (abs(u - mu) - 0.5) / math.sqrt(var)
    return u, min(1.0, math.erfc(z / math.sqrt(2)))


def holm(rows, alpha=0.05, family_size=0):
    """Holm's step-down correction over every row that carries a p: sorted by p, the row of rank k (from 0) stays significant while p <= alpha / (m - k);
    after the first that fails, every later one fails too. Sets row['holm'] True / False; rows without p (too few runs) are left as they are."""
    ps = sorted((r for r in rows if isinstance(r.get('p'), (int, float))), key=lambda r: r['p']); m = max(family_size, len(ps)); ok = True
    for k, r in enumerate(ps):
        ok = ok and r['p'] <= alpha / (m - k); r['holm'] = ok
    return rows


def min_reps(m, alpha=0.05):
    """The fewest runs per side (2..20) at which the exact two-sided Mann-Whitney test can reach Holm's strictest level alpha / m: its smallest p is 2 / C(2n, n)."""
    return next((n for n in range(2, 21) if 2 / math.comb(2 * n, n) <= alpha / m), 21)


def boot_median_diff(a, b, rounds=4000, seed=7):
    """B − A 中位数差与自助法 95% 区间（各组各自重抽样，固定种子）。 | B - A median difference with a bootstrap 95% interval (each group resampled separately, fixed seed)."""
    rnd = random.Random(seed)
    d = statistics.median(b) - statistics.median(a)
    ds = sorted(statistics.median(rnd.choices(b, k=len(b))) - statistics.median(rnd.choices(a, k=len(a))) for _ in range(rounds))
    return d, ds[int(0.025 * rounds)], ds[int(0.975 * rounds) - 1]


# ---------- 环境 | Environment ----------
def sh(*cmd):
    try: return subprocess.run(cmd, capture_output=True, text=True, timeout=20, check=False).stdout.strip()
    except (OSError, subprocess.SubprocessError): return ''


def thermal_reading(t):
    """Distinguish Apple's explicit no-warning messages from missing or failed telemetry."""
    lim = re.search(r'CPU_Speed_Limit\s*=\s*(\d+)', t)
    limit = int(lim.group(1)) if lim else None
    thermal_note = 'No thermal warning level has been recorded'
    performance_note = 'No performance warning level has been recorded'
    warnings = t.replace(thermal_note, '').replace(performance_note, '')
    warn = bool(re.search(r'(?:thermal|performance) warning level', warnings, re.I))
    available = (not re.search(r'\berror\b|\bfailed\b', t, re.I)
                 and (limit is None or 0 <= limit <= 100)
                 and (thermal_note in t or bool(re.search(r'thermal warning level', t, re.I)))
                 and (limit is not None or 'No CPU power status has been recorded' in t))
    return dict(available=available, nominal=available and not warn and (limit is None or limit >= 100),
                cpu_speed_limit=limit, warning=warn if available else None)


def thermal():
    try:
        status = subprocess.run(['pmset', '-g', 'therm'], capture_output=True, text=True, timeout=20, check=True)
    except (OSError, subprocess.SubprocessError):
        return thermal_reading('')
    return thermal_reading(status.stdout)


def thermal_issue(reading, when):
    state = 'not nominal' if reading.get('available') else 'unavailable'
    return dict(what=f'thermal telemetry {state} {when} run')


def environment() -> dict[str, Any]:
    rev = sh('git', '-C', scenario.DM, 'rev-parse', '--short=12', 'HEAD'); dirty = bool(sh('git', '-C', scenario.DM, 'status', '--porcelain', '--untracked-files=no'))
    return dict(git=dict(rev=rev, dirty=dirty), bgrun=0, model=sh('sysctl', '-n', 'hw.model'), os=f"{platform.system()} {platform.mac_ver()[0]}",
                cpu=sh('sysctl', '-n', 'machdep.cpu.brand_string'), game_mode=re.sub(r'\x1b\[[0-9;]*m', '', sh('xcrun', 'gamepolicyctl', 'game-mode', 'status')).splitlines()[:2])


def wait_cool(limit_s):
    t0 = time.time(); th = thermal()
    while th['available'] and not th['nominal'] and time.time() - t0 < limit_s:
        print(f"  温控未回落，等 10 秒 | thermal not nominal ({th}), waiting 10 s", flush=True); time.sleep(10); th = thermal()
    return th, round(time.time() - t0, 1)


# ---------- 跑一遍 | One run ----------
def series_stats(v):
    v = [x for x in v if x >= 0]
    return dict(mean=round(statistics.fmean(v), 4), p50=round(pct(v, 50), 4), p95=round(pct(v, 95), 4), p99=round(pct(v, 99), 4)) if v else {}


def nvn_rows(path):
    """DM_NVN_TSV 的 @ 计时行 → {帧号: {指标: 值}}。 | The @ timing rows of DM_NVN_TSV -> {frame: {metric: value}}."""
    out: dict[int, dict[str, float]] = {}
    if not os.path.exists(path): return out
    with open(path, encoding='utf-8', errors='replace') as f:
        for line in f:
            p = line.rstrip('\n').split('\t')
            if len(p) != 3 or not p[1].startswith('@'): continue
            try: out.setdefault(int(p[0]), {})[p[1][1:]] = float(p[2])
            except ValueError: pass
    return out


def segments(run_dir):
    evs = dmevents.load(os.path.join(run_dir, 'events.ndjson')) if os.path.exists(os.path.join(run_dir, 'events.ndjson')) else []
    marks = [(e['t'], e.get('name'), e.get('frame')) for e in evs if e['ev'] == 'mark']
    nv = nvn_rows(os.path.join(run_dir, 'nvn.tsv'))
    rows = []
    fp = os.path.join(run_dir, 'frames.tsv')
    if os.path.exists(fp):
        with open(fp, encoding='utf-8') as f:
            next(f, None)
            for line in f:
                p = line.split('\t')
                if len(p) == 2:
                    try: rows.append((float(p[0]), float(p[1])))
                    except ValueError: pass
    out = {}
    for (t0, name, f0), (t1, _, f1) in zip(marks, marks[1:], strict=False):
        if name == 'end': continue
        seg: dict[str, Any] = dict(seconds=round(t1 - t0, 3), present=seg_stats([iv for t, iv in rows if t0 <= t < t1]))
        if f0 is not None and f1 is not None:
            frames = [nv[f] for f in range(f0, f1) if f in nv]
            seg['frames'] = len(frames)
            for sname in SERIES:
                st = series_stats([fr[sname] for fr in frames if sname in fr])
                if st: seg[sname] = st
        out[name] = seg
    return out


def metric(seg, path):
    """「序列.统计」取值（present.p95_ms、work_ms.p95 …），没有返回 None。 | Value of "series.stat" (present.p95_ms, work_ms.p95 ...), None when absent."""
    a, b = path.split('.', 1)
    v = seg.get(a, {}).get(b) if isinstance(seg.get(a), dict) else None
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None


def window_info(run_dir):
    """The rep's last `window` event and whether the game really had the front (a real `app state=active`): was it in front and in real full screen."""
    f = os.path.join(run_dir, 'events.ndjson')
    evs = dmevents.load(f) if os.path.exists(f) else []
    w = next((e for e in reversed(evs) if e.get('ev') == 'window'), None)
    return dict({k: w.get(k) for k in ('cw', 'ch', 'dw', 'dh', 'full', 'emu', 'active', 'key')} if w else {},
                had_front=any(e.get('ev') == 'app' and e.get('state') == 'active' and not e.get('emu') for e in evs))


def run_once(route, backend, out_dir, env, host, cool, mpt=False, redo=None) -> dict[str, Any]:
    redo = REDO if redo is None else redo
    env = {k: v.replace('{dir}', out_dir) for k, v in env.items()}   # {dir} in a value = this run's own folder (DM_NVN_PASSGPU={dir}/passgpu.tsv); a redo reuses the folder name
    th0, waited = wait_cool(cool)
    saved = {k: os.environ.get(k) for k in list(env) + ['DM_FRAMES', 'DM_STATEREP', 'SCN_DMHOST', 'DM_NVN_TSV', 'DM_NVN_TSV_CALLS', 'DM_TEST_BGRUN']}
    os.environ.update(env); os.environ['DM_FRAMES'] = os.path.join(out_dir, 'frames.tsv'); os.environ['DM_STATEREP'] = '1'
    os.environ['DM_NVN_TSV'] = os.path.join(out_dir, 'nvn.tsv'); os.environ['DM_NVN_TSV_CALLS'] = '0'
    os.environ['DM_TEST_BGRUN'] = '0'   # benchmarks run in front: real activation, real full screen, real presented times
    if host: os.environ['SCN_DMHOST'] = host
    lst: dict[str, Any] = {}; attempt = 0
    try:
        while True:
            if attempt:   # a disturbed attempt: cool down, keep its folder as .disturbedK and redo the rep in a fresh folder of the same name (DM_FRAMES, DM_NVN_TSV stay valid)
                th0, waited = wait_cool(cool)
                os.rename(out_dir, f'{out_dir}.disturbed{attempt}')
            os.makedirs(out_dir, exist_ok=True)
            if not th0['nominal']:
                issue = thermal_issue(th0, 'before')
                return dict(ok=False, reason=issue['what'], disturbed=[issue], attempts=attempt, window={},
                            thermal_before=th0, cooled_s=waited, thermal_after=None, segments={}, metalperftrace=None, dir=out_dir)
            runner = scenario.Runner(route, backend, out_dir, False)
            if mpt:   # 系统的 Metal 读数（metalperftrace listen）陪跑整遍 | the system's Metal readings (metalperftrace listen) for the whole run
                import gpucap   # noqa: PLC0415
                def attach(b):
                    pid = b.pid()
                    if pid: lst['l'] = gpucap.Listener(pid)
                runner.on_started = attach
            res, code = runner.go()
            if 'l' in lst: lst['mpt'] = lst.pop('l').stop(os.path.join(out_dir, 'metalperftrace.json'))
            dist = res.get('disturbed') or []
            th1 = thermal()
            if code == 0 and not th1['nominal']:
                dist = [*dist, thermal_issue(th1, 'after')]
            if not dist or attempt >= redo or not th1.get('available', True): break
            attempt += 1
            print(f"  disturbed ({'; '.join(x['what'] for x in dist)[:120]}), redo {attempt}/{redo}", flush=True)
        if code == 0 and not dist and os.path.exists(os.path.join(out_dir, 'events.ndjson')):   # boot stages go into the history ledger (boothist.py): accepted reps only
            import boothist   # noqa: PLC0415
            boothist.record([os.path.join(out_dir, 'events.ndjson')], f'bench:{backend}')
    finally:
        for k, v in saved.items():
            if v is None: os.environ.pop(k, None)
            else: os.environ[k] = v
    return dict(ok=code == 0 and not dist, reason=res.get('reason'), disturbed=dist, attempts=attempt + 1, window=window_info(out_dir), thermal_before=th0, cooled_s=waited,
                thermal_after=th1, segments=segments(out_dir), metalperftrace=lst.get('mpt'), dir=out_dir)


def rep_verdict(reps):
    """OK, RED (a rep failed for real) or NOT_JUDGED (the only failures are reps still disturbed after their redos)."""
    if any(not r['ok'] and not r.get('disturbed') for r in reps): return 'RED'
    return 'NOT_JUDGED' if any(r.get('disturbed') for r in reps) else 'OK'


def not_judged_line(tag, name, reps):
    bad = [r for r in reps if r.get('disturbed')]
    return f"⚪ {tag} {name} not judged: {len(bad)} of {len(reps)} runs disturbed ({'; '.join(x['what'] for r in bad for x in r['disturbed'])[:160]})"


def summarize(reps):
    """每段每个指标取各遍的中位数。 | Per segment and metric, the median over the runs."""
    names = sorted({n for r in reps if r['ok'] for n in r['segments']})
    out: dict[str, Any] = {}
    for n in names:
        segs = [r['segments'][n] for r in reps if r['ok'] and n in r['segments']]
        row: dict[str, Any] = dict(runs=len(segs))
        for m in METRICS:
            vals = [x for x in (metric(sg, m) for sg in segs) if x is not None]
            if vals: row[m] = round(statistics.median(vals), 4)
        out[n] = row
    return out


def parse_env(items):
    """K=V pairs separated by spaces; shell quoting keeps a value with spaces whole (DM_MAC_APP='…/D2R Metal.app')"""
    out = {}
    for it in items or []:
        for kv in shlex.split(it):
            if '=' in kv: k, v = kv.split('=', 1); out[k] = v
    return out


def picture_env(name, backend, user_env):
    """The picture a run uses (dm/tools/picture.py): 'rec' (default) = this Mac's Recommended in full screen (cli: every picture key pinned +
    DM_TEST_FULLSCREEN_AT=1; mac-app: the test copy takes its own Recommended, DM_TEST_VIDEO_FIRSTBOOT=1), rec75 / phone likewise, 'orig' = the
    host's own defaults, windowed. The caller's env wins; it may size or switch the window itself (DM_TEST_WINSIZE / DM_TEST_FULLSCREEN_AT)."""
    return picture.env(name, backend, user_env)


def route_segments(route):
    marks = [step['kw'].get('name') for step in scenario.parse(route)[1] if step['op'] == 'mark']
    if len(marks) < 2 or marks[-1] != 'end' or not all(marks) or len(set(marks)) != len(marks):
        raise scenario.ScenarioError('timed routes need distinct named segments followed by mark end')
    return marks[:-1]


def cmd_run(a):
    stamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S'); name = os.path.splitext(os.path.basename(a.route))[0]
    base = os.path.join(DM_ROOT, 'run', 'bench', f'{name}_{stamp}')
    env = picture_env(a.picture, a.backend, parse_env(a.env)); reps = []
    for i in range(a.reps):
        print(f'== 第 {i + 1}/{a.reps} 遍 | run {i + 1}/{a.reps}', flush=True)
        reps.append(run_once(a.route, a.backend, os.path.join(base, f'r{i + 1}'), env, a.host, a.cool, a.mpt))
    verdict = rep_verdict(reps)
    missing = [f"r{i}/{s}" for i, r in enumerate(reps, 1) if r['ok'] for s in a.segments
               if not any(metric(r['segments'].get(s, {}), m) is not None for m in METRICS)]
    if missing and verdict == 'OK': verdict = 'NOT_JUDGED'
    res = dict(schema='bench/1', route=name, backend=a.backend, picture=a.picture, started=stamp, env=env, host=a.host, environment=environment(), verdict=verdict, missing=missing, reps=reps, summary=summarize(reps))
    out = a.out or os.path.join(base, 'bench.json')
    with open(out, 'w', encoding='utf-8') as f: json.dump(res, f, ensure_ascii=False, indent=1)
    finish(base, a)
    show(res)
    if verdict == 'NOT_JUDGED' and missing and not any(r.get('disturbed') for r in reps): print(f"⚪ BENCH {name} not judged: no measurements for {', '.join(missing)} → {out}")
    elif verdict == 'NOT_JUDGED': print(not_judged_line('BENCH', name, reps) + f' → {out}')
    else: print(f"BENCH {verdict} {name} {sum(r['ok'] for r in reps)}/{len(reps)} 遍 | runs → {out}")
    print('RESULT ' + json.dumps(dict(name='bench', verdict={'NOT_JUDGED': 'UNAVAILABLE'}.get(verdict, verdict), route=name, summary=res['summary'], file=out), ensure_ascii=False))
    return {'OK': 0, 'NOT_JUDGED': 3}.get(verdict, 1)


def show(res):
    nan = float('nan')
    for n, s in res['summary'].items():
        print(f"  {n:<10} {s.get('runs', 0)} 遍 | runs  {s.get('present.fps', nan):6.2f} fps  上屏 | present p95 {s.get('present.p95_ms', nan):6.2f} ms  slow {100 * s.get('present.slow_share', 0):.1f}%"
              f"  CPU p50 {s.get('cpu_ms.p50', nan):5.2f} p95 {s.get('cpu_ms.p95', nan):5.2f}  NVN p50 {s.get('nvn_ms.p50', nan):5.2f} p95 {s.get('nvn_ms.p95', nan):5.2f}  GPU p50 {s.get('gpu_ms.p50', nan):5.2f} p95 {s.get('gpu_ms.p95', nan):5.2f} ms")


def run_spread(reps, order):
    """Describe dispersion and AB versus BA ordering. Never drop outliers or change the statistical decision."""
    if (not order or len(order) % 2 or order != ('ABBA' * math.ceil(len(order) / 4))[:len(order)]
            or any(len(reps.get(side, [])) != order.count(side) for side in 'AB')):
        return {}
    runs = {k: iter(reps[k]) for k in 'AB'}
    slots = [next(runs[k]) for k in order]
    segments_seen = sorted({name for r in slots for name in r['segments']})
    result: dict[str, Any] = {}
    for seg in segments_seen:
        rows = [r['segments'].get(seg, {}) for r in slots]
        if any(not r['ok'] or r.get('disturbed') or r.get('window', {}).get('had_front') is not True
               or (metric(s, 'present.frames') or 0) <= 0 for r, s in zip(slots, rows, strict=True)):
            continue
        measures = {}
        for name in ('cpu_ms.p50', 'proc_cpu_ms.p50', 'proc_mj.p50', 'gpu_ms.p50', 'draws.p50', 'present.frames'):
            values = [v for row in rows if (v := metric(row, name)) is not None and v >= 0]
            if len(values) != len(slots):
                continue
            stats: dict[str, Any] = {}
            for side in 'AB':
                subset = [(v, i) for i, v in enumerate(values, 1) if order[i - 1] == side]
                lo, low_slot = min(subset)
                hi, high_slot = max(subset)
                stats[side] = dict(low=lo, high=hi, low_slot=low_slot, high_slot=high_slot)
            if len(order) % 4 == 0:
                # Both sets use B minus A, even when B was presented first.
                stats['mean_ab'] = round(statistics.fmean(values[i + 1] - values[i] for i in range(0, len(order), 4)), 5)
                stats['mean_ba'] = round(statistics.fmean(values[i + 2] - values[i + 3] for i in range(0, len(order), 4)), 5)
            measures[name] = stats
        result[seg] = measures
    return result


def print_spread(spread):
    for seg, measures in spread.items():
        for name, values in measures.items():
            bounds = ' '.join(f"{side} {values[side]['low']:g}..{values[side]['high']:g}" for side in 'AB')
            order = f"  mean B−A by order AB {values['mean_ab']:+g} BA {values['mean_ba']:+g}" if 'mean_ab' in values else ''
            print(f"  range {seg} {name}  {bounds}{order}")


def cmd_ab(a):
    stamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S'); name = os.path.splitext(os.path.basename(a.route))[0]
    base = os.path.join(DM_ROOT, 'run', 'bench', f'{name}_ab_{stamp}')
    var = {'A': (picture_env(a.picture, a.backend, parse_env([a.a_env])), a.a_host), 'B': (picture_env(a.picture, a.backend, parse_env([a.b_env])), a.b_host)}
    order = ''.join('ABBA' for _ in range(math.ceil(a.reps / 2)))[:2 * a.reps]   # 每个变体 reps 遍 | reps runs per variant
    reps = {'A': [], 'B': []}
    for i, v in enumerate(order, 1):
        print(f'== {i}/{len(order)} 变体 | variant {v}', flush=True)
        env, host = var[v]; reps[v].append(run_once(a.route, a.backend, os.path.join(base, f'{i:02d}{v}'), env, host, a.cool))
    rows = compare(reps, a.metric)
    envinfo = environment()
    all_reps = reps['A'] + reps['B']
    verdict = rep_verdict(all_reps)
    gaps = not_judged(rows, [a.metric], a.segments)
    if gaps and verdict == 'OK': verdict = 'NOT_JUDGED'
    res = dict(schema='bench-ab/1', route=name, backend=a.backend, picture=a.picture, started=stamp, order=order, a=dict(env=var['A'][0], host=a.a_host), b=dict(env=var['B'][0], host=a.b_host),
               environment=envinfo, rows=rows, reps=reps, verdict=verdict, metric=a.metric, not_judged=gaps)
    out = a.out or os.path.join(base, 'ab.json')
    res['run_spread'] = run_spread(reps, order)
    print_spread(res['run_spread'])
    with open(out, 'w', encoding='utf-8') as f: json.dump(res, f, ensure_ascii=False, indent=1)
    finish(base, a)
    if verdict == 'OK':
        ledger = ledger_write(stamp, envinfo, f'{name}@{a.picture}', a.metric, a.a_env or a.a_host or '-', a.b_env or a.b_host or '-', rows)
        print(f"BENCH-AB OK {name} → {out} (ledger {ledger})")
    elif verdict == 'RED': print(f"BENCH-AB RED {name} → {out}")
    elif any(r.get('disturbed') for r in all_reps): print(not_judged_line('BENCH-AB', name, all_reps) + f' → {out}')
    else: print(f"⚪ BENCH-AB {name} not judged: insufficient {a.metric} samples for {', '.join(gaps[a.metric])} → {out}")
    print('RESULT ' + json.dumps(dict(name='bench-ab', verdict={'NOT_JUDGED': 'UNAVAILABLE'}.get(verdict, verdict), route=name, rows=[{k: r.get(k) for k in ('segment', 'diff', 'ci95', 'p', 'verdict')} for r in rows], file=out), ensure_ascii=False))
    return {'OK': 0, 'NOT_JUDGED': 3}.get(verdict, 1)


def compare(reps, m):
    """A / B 各遍按段取指标 m：Mann-Whitney + 中位数差的自助区间，判「没差别 / B 慢 / B 快」。 | Per segment, metric m over the A / B runs: Mann-Whitney + bootstrap interval of the median difference, judged "no difference / B slower / B faster"."""
    rows = []
    segs = sorted({n for v in reps.values() for r in v if r['ok'] for n in r['segments']})
    expected = {side: sum(r['ok'] for r in runs) for side, runs in reps.items()}
    for n in segs:
        va = [x for x in (metric(r['segments'].get(n, {}), m) for r in reps['A'] if r['ok']) if x is not None]
        vb = [x for x in (metric(r['segments'].get(n, {}), m) for r in reps['B'] if r['ok']) if x is not None]
        if len(va) != expected['A'] or len(vb) != expected['B'] or min(len(va), len(vb)) < 2:
            rows.append(dict(segment=n, metric=m, verdict='not enough runs', a=va, b=vb))
            continue
        u, p = mann_whitney(va, vb); d, lo, hi = boot_median_diff(va, vb)
        worse = not m.endswith('.fps')   # 除了 fps，越大越差 | except fps, larger is worse
        sig = p < 0.05 and (lo > 0 or hi < 0)
        verdict = 'no difference' if not sig else ('B slower' if (d > 0) == worse else 'B faster')
        rows.append(dict(segment=n, metric=m, a=va, b=vb, median_a=statistics.median(va), median_b=statistics.median(vb), diff=round(d, 4), ci95=[round(lo, 4), round(hi, 4)], u=u, p=p, verdict=verdict))
        print(f"  {n:<10} {m}: A {statistics.median(va):.3f} B {statistics.median(vb):.3f}  B−A {d:+.3f} [{lo:+.3f}, {hi:+.3f}]  p {p:.3f}  → {verdict}")
    return rows


def ledger_write(stamp, envinfo, name, m, a_label, b_label, rows):
    ledger = os.path.join(DM_ROOT, 'run', 'bench', 'ledger.tsv'); os.makedirs(os.path.dirname(ledger), exist_ok=True)
    new = not os.path.exists(ledger)
    with open(ledger, 'a', encoding='utf-8') as f:
        if new: f.write('时刻 | time\t提交 | rev\t路线 | route\t段 | segment\t指标 | metric\tA\tB\t每组遍数 | runs\tA 中位 | median A\tB 中位 | median B\tB−A\t区间 | CI95\tp\t结论 | verdict\n')
        rev = envinfo['git']['rev']
        for r in rows:
            if 'diff' not in r: continue
            verdict = r['verdict'] + (f" (Holm {'ok' if r['holm'] else 'n.s.'})" if 'holm' in r else '')
            f.write(f"{stamp}\t{rev}\t{name}\t{r['segment']}\t{m}\t{a_label}\t{b_label}\t{len(r['a'])}/{len(r['b'])}\t{r['median_a']:.4f}\t{r['median_b']:.4f}\t{r['diff']:+.4f}\t[{r['ci95'][0]:+.4f}, {r['ci95'][1]:+.4f}]\t{r['p']:.4f}\t{verdict}\n")
    return ledger


# ---------- reasons: every thread sampled ----------


def cmd_profile(a):
    """One run with every thread of the process sampled (dm/host/dm_sampler.c), and the reasons behind its numbers (bench_why.py)"""
    import bench_why   # noqa: PLC0415
    stamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S'); name = os.path.splitext(os.path.basename(a.route))[0]
    out = os.path.join(DM_ROOT, 'run', 'bench', f'{name}_profile_{stamp}')
    r = run_once(a.route, a.backend, out, picture_env(a.picture, a.backend, {'DM_SAMPLER': f'{a.ms}:{{dir}}/prof.tsv', **parse_env(a.env or [])}), a.host, a.cool)
    res: dict[str, Any]
    res, smp, names = bench_why.analyse(out)
    res.update(route=name, picture=a.picture, ms=a.ms, ok=r['ok'], segments_timing=r['segments'],
               thermal_before=r['thermal_before'], thermal_after=r['thermal_after'], disturbed=r['disturbed'])
    verdict = rep_verdict([r])
    missing = [s for s in a.segments if not res['segments'].get(s, {}).get('hot')]
    if verdict == 'OK' and missing:
        verdict = 'NOT_JUDGED'
    res.update(verdict=verdict, missing=missing)
    with open(os.path.join(out, 'why.json'), 'w', encoding='utf-8') as f: json.dump(res, f, ensure_ascii=False, indent=1)
    finish(out, a)
    if smp: bench_why.folded(smp, names, os.path.join(out, 'stacks.folded'))
    bench_why.report(res, a.top)
    for fl in res['flags']: print(f'⚠️ {fl}: the samples are off, so the hot tables are only a guide')
    if r.get('disturbed'): print(not_judged_line('BENCH-PROFILE', name, [r]))
    elif verdict == 'NOT_JUDGED': print(f"⚪ BENCH-PROFILE {name} not judged: missing samples for {', '.join(missing)}")
    else: print(f"BENCH-PROFILE {verdict} {name} → {os.path.join(out, 'why.json')}")
    print('RESULT ' + json.dumps(dict(name='bench-profile', verdict={'NOT_JUDGED': 'UNAVAILABLE'}.get(verdict, verdict), route=name, late={k: len(v['late']) for k, v in res['segments'].items()}, flags=res['flags'], file=os.path.join(out, 'why.json')), ensure_ascii=False))
    return {'OK': 0, 'NOT_JUDGED': 3}.get(verdict, 1)


# ---------- real headroom: known GPU work until frames miss ----------
HEADROOM_LATE = 0.01   # a step with more than this share of frames a refresh late or not shown has run out of room


def headroom_fit(rows, period) -> dict[str, Any]:
    """rows: dict(n, gpu_ms, late) by rising load n (DM_TEST_LOAD=gpu:<n>). The GPU lowers its clock to fill the frame, so gpu_ms says nothing until the clock is at full, where it rises in step with the
    load, late frames or not. A line through the two heaviest steps gives the cost of a step, and where it meets no load is the frame's own work at full clock; what's left of the period is free.
    last_clean_n: the heaviest load before the first step that ran out of room."""
    clean = []
    for r in rows:
        if r['late'] > HEADROOM_LATE: break
        clean.append(r)
    out = dict(last_clean_n=clean[-1]['n'] if clean else None, ms_per_n=None, own_work_ms=None, free_ms=None)
    if len(rows) >= 2 and rows[-1]['n'] > rows[-2]['n']:
        k = (rows[-1]['gpu_ms'] - rows[-2]['gpu_ms']) / (rows[-1]['n'] - rows[-2]['n'])
        if k > 0: own = rows[-1]['gpu_ms'] - k * rows[-1]['n']; out.update(ms_per_n=round(k, 6), own_work_ms=round(own, 2), free_ms=round(period - own, 2))
    return out


def cmd_headroom(a):
    """One run per load, per segment: how much known GPU work fits before frames start to miss"""
    stamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S'); name = os.path.splitext(os.path.basename(a.route))[0]; steps = [int(x) for x in a.steps.split(',')]
    root = os.path.join(DM_ROOT, 'run', 'bench', f'{name}_headroom_{stamp}'); rows = collections.defaultdict(list); periods = {}
    extra = parse_env(a.env or [])
    readings = []
    for n in steps:
        load = f"gpu:{n}" if n else None; env = dict(extra, **({'DM_TEST_LOAD': load} if load else {}))
        r = run_once(a.route, a.backend, os.path.join(root, f'n{n}'), picture_env(a.picture, a.backend, env), a.host, a.cool)
        readings.append(dict(n=n, before=r['thermal_before'], after=r['thermal_after'], disturbed=r['disturbed']))
        if not r['ok']: print(f'  load {n}: the run failed, so the sweep stops here'); break
        for seg, sg in (r.get('segments') or {}).items():
            fr, gpu, slow, dropped, p50 = metric(sg, 'present.frames'), metric(sg, 'gpu_ms.p50'), metric(sg, 'present.slow_share'), metric(sg, 'present.dropped'), metric(sg, 'present.p50_ms')
            if (fr is None or fr <= 0 or gpu is None or gpu < 0 or p50 is None or p50 <= 0
                    or slow is None or not 0 <= slow <= 1 or dropped is None or dropped < 0):
                continue
            periods[seg] = min(periods.get(seg, 1e9), p50)
            # a frame rate that has fallen to the next even rate reads as steady, but it's the target that was missed
            late = 1.0 if p50 > periods[seg] * 1.25 else slow + dropped / fr
            rows[seg].append(dict(n=n, gpu_ms=round(gpu, 2), late=round(late, 4), fps=metric(sg, 'present.fps')))
            print(f"  load {n:>6} {seg:<8} GPU {gpu:6.2f} ms  a refresh late or not shown {100 * late:5.2f}%")
    res: dict[str, Any] = dict(route=name, picture=a.picture, steps=steps, env=extra, segments={}, thermal=readings)
    for seg, rr in rows.items():
        complete = [row['n'] for row in rr] == steps
        fit = headroom_fit(rr if complete else [], periods[seg])
        res['segments'][seg] = dict(rows=rr, period_ms=periods[seg], complete=complete, **fit)
        if not complete:
            print(f"{seg}: incomplete sweep ({len(rr)} of {len(steps)} loads measured)")
            continue
        print(f"{seg}: period {periods[seg]:.2f} ms; " + (f"own work {fit['own_work_ms']:.1f} ms at full clock, about {fit['free_ms']:.1f} ms free, {fit['ms_per_n'] * 1000:.2f} ms per 1000 of load; heaviest clean load {fit['last_clean_n']}" if fit['free_ms'] is not None else f"no fit (heaviest clean load {fit['last_clean_n']}): raise the steps"))
    missing = [s for s in a.segments if res['segments'].get(s, {}).get('free_ms') is None]
    res['verdict'] = 'RED' if not r['ok'] and not r.get('disturbed') else 'UNAVAILABLE' if missing or not r['ok'] else 'OK'
    res['missing'] = missing
    if res['verdict'] == 'UNAVAILABLE':
        print(f"⚪ BENCH-HEADROOM {name} not judged: missing fits {missing}, disturbed {r.get('disturbed')}")
    with open(os.path.join(root, 'headroom.json'), 'w', encoding='utf-8') as f: json.dump(res, f, ensure_ascii=False, indent=1)
    finish(root, a)
    print('RESULT ' + json.dumps(dict(name='bench-headroom', verdict=res['verdict'], route=name, segments={k: {x: v[x] for x in ('own_work_ms', 'free_ms', 'last_clean_n')} for k, v in res['segments'].items()}, file=os.path.join(root, 'headroom.json'))))
    return {'OK': 0, 'UNAVAILABLE': 3, 'RED': 1}[res['verdict']]


# ---------- 对留存基线的回归 A/B | regression A/B against a kept baseline ----------
BASE = os.path.join(DM_ROOT, 'run', 'bench', 'baseline')


def current_host():
    h = os.path.join(scenario.DM, 'host', 'dmhost')
    if subprocess.run(['make', '-s', '-C', os.path.dirname(h), 'dmhost'], capture_output=True, check=False).returncode: raise scenario.ScenarioError('host build failed')
    return h


def clone(src, dst):
    """Copies the folder src to dst (which must not exist): an APFS clone (cp -cR, blocks shared until either side changes), else a plain copy."""
    if subprocess.run(['cp', '-cR', src, dst], capture_output=True, check=False).returncode == 0: return
    shutil.rmtree(dst, ignore_errors=True); shutil.copytree(src, dst, symlinks=True)


def snapshot(src_host, product_dir, msl_root, chain, product, d, git=None):
    """Keeps a host with everything it runs on as baseline folder d: the host and the tables it reads beside itself (host/tables, ../gfx/nvn/*.tsv,
    nvn_mtl.m exe_rel), the rewrite output it was built against (product/) and its shader library (msl/b-<chain>/), plus meta.json.
    The whole snapshot is built in d.new and renamed into place at the end, so saving twice into one folder never nests a copy inside an old one.
    Returns (ok, d or the reason); on a refusal d is left as it was."""
    lib = os.path.join(msl_root, 'b-' + chain)
    if not os.path.isdir(lib): return False, f'shader library {lib} is missing (./setup.sh)'
    if not os.path.isdir(product_dir): return False, f'rewrite output {product_dir} is missing (./setup.sh)'
    with open(src_host, 'rb') as f:
        if chain.encode() not in f.read(): return False, 'host was built from another shader chain'
    t = d + '.new'; shutil.rmtree(t, ignore_errors=True)
    os.makedirs(os.path.join(t, 'host')); os.makedirs(os.path.join(t, 'gfx', 'nvn')); os.makedirs(os.path.join(t, 'msl'))
    shutil.copy2(src_host, os.path.join(t, 'host', 'dmhost'))
    if os.path.isdir(os.path.join(os.path.dirname(src_host), 'tables')):   # the game-derived tables it reads beside itself (dm/host/dm_tables.h)
        shutil.copytree(os.path.join(os.path.dirname(src_host), 'tables'), os.path.join(t, 'host', 'tables'))
    for x in glob.glob(os.path.join(os.path.dirname(src_host), '..', 'gfx', 'nvn', '*.tsv')): shutil.copy2(x, os.path.join(t, 'gfx', 'nvn', os.path.basename(x)))   # shader map, c1 list...
    clone(product_dir, os.path.join(t, 'product')); clone(lib, os.path.join(t, 'msl', 'b-' + chain))
    with open(src_host, 'rb') as f: sha = hashlib.sha256(f.read()).hexdigest()
    meta = dict(rev=(git or {}).get('rev'), dirty=(git or {}).get('dirty'), product=product, chain=chain, saved=datetime.datetime.now().isoformat(timespec='seconds'), host_sha256=sha)
    with open(os.path.join(t, 'meta.json'), 'w', encoding='utf-8') as f: json.dump(meta, f, indent=1)
    old = d + '.old'; shutil.rmtree(old, ignore_errors=True)
    if os.path.exists(d): os.rename(d, old)
    os.rename(t, d); shutil.rmtree(old, ignore_errors=True)
    return True, d


def baseline_meta(d):
    try:
        with open(os.path.join(d, 'meta.json'), encoding='utf-8') as f: return json.load(f)
    except (OSError, ValueError): return None


def baseline_env(d):
    """The environment that runs a kept host on its own rewrite output and shader library; None when the baseline has no such snapshot."""
    m = baseline_meta(d)
    if not m or not m.get('chain') or not os.path.isdir(os.path.join(d, 'product')) or not os.path.isdir(os.path.join(d, 'msl', 'b-' + m['chain'])): return None
    return {'SCN_PRODUCT': os.path.join(d, 'product'), 'DM_MSL_DIR': os.path.join(d, 'msl')}


def current_product():
    with open(os.path.join(scenario.DM, 'PRODUCT'), encoding='utf-8') as f: return f.read().strip()


def cmd_baseline(a):
    if a.name and (not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*', a.name) or a.name == 'current' or a.name.endswith(('.new', '.old'))):
        print(f'🔴 BENCH-BASELINE bad name {a.name!r} (letters, digits, . _ -; not current, not *.new / *.old)'); return 2
    src = os.path.abspath(a.host) if a.host else current_host()
    git = environment()['git']; name = a.name or git.get('rev') or 'unknown'; d = os.path.join(BASE, name)
    chain = workspace_prune.current_chain()
    if not chain: print('🔴 BENCH-BASELINE no DMSH_CHAIN in dm/gfx/nvn/dmsh_chain.h (./setup.sh)'); return 1
    product_dir = subprocess.run(['bash', os.path.join(scenario.DM, 'tools', 'product.sh'), 'path', 'touch'], capture_output=True, text=True, check=False).stdout.strip()
    msl_root = os.environ.get('DM_MSL_DIR') or os.path.join(DM_ROOT, 'build', 'cache', 'metal_shader_cache')
    os.makedirs(BASE, exist_ok=True)
    ok, why = snapshot(src, product_dir, msl_root, chain, current_product(), d, git)
    if not ok: print(f'🔴 BENCH-BASELINE {why}'); return 1
    cur = os.path.join(BASE, 'current')
    if os.path.lexists(cur): os.remove(cur)
    os.symlink(name, cur)
    print(f"BENCH-BASELINE OK {name} → {d} (rev {git.get('rev')}{' dirty' if git.get('dirty') else ''}, product {current_product()}, chain b-{chain}); current → {name}"); return 0


def cmd_regress(a):
    base = os.path.join(BASE, 'current', 'host', 'dmhost')
    if not os.path.exists(base): print('⚪ BENCH-REGRESS no baseline (bench.py baseline save)'); return 3
    bdir = os.path.realpath(os.path.join(BASE, 'current')); bname = os.path.basename(bdir); benv = baseline_env(bdir)
    if benv is None:
        print(f'⚪ BENCH-REGRESS the kept baseline {bname} has no rewrite output / shader library snapshot (bench.py baseline save again)'); return 3
    metrics = [m for m in a.metrics.split(',') if m]; bad = [m for m in metrics if m not in METRICS]
    if bad or not metrics: print(f'🔴 BENCH-REGRESS unknown metric {bad or a.metrics!r}'); return 2
    # Runs guard: the route's segments x the metrics are the comparisons Holm corrects for; with too few runs no row could ever be significant
    segs = a.segments
    ncmp = len(metrics) * max(len(segs), 1); need = min_reps(ncmp)
    if a.reps < need:
        print(f'🔴 BENCH-REGRESS --reps {a.reps} cannot reach significance over {ncmp} comparisons (smallest p {2 / math.comb(2 * a.reps, a.reps):.4f} > {0.05 / ncmp:.4f}); use --reps {need}'); return 2
    bmeta = baseline_meta(bdir) or {}
    stamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S'); name = os.path.splitext(os.path.basename(a.route))[0]
    out = os.path.join(DM_ROOT, 'run', 'bench', f'{name}_regress_{stamp}')
    hosts = {'A': os.path.realpath(base), 'B': current_host()}
    sides = dict(baseline=dict(name=bname, rev=bmeta.get('rev'), product=bmeta.get('product'), chain=bmeta.get('chain')),
                 current=dict(rev=environment()['git'].get('rev'), product=current_product(), chain=workspace_prune.current_chain()))
    print(f"baseline {bname}: {sides['baseline']['product']} b-{sides['baseline']['chain']}; current: {sides['current']['product']} b-{sides['current']['chain']}", flush=True)
    order = ''.join('ABBA' for _ in range(math.ceil(a.reps / 2)))[:2 * a.reps]; reps: dict[str, list] = {'A': [], 'B': []}
    for i, v in enumerate(order, 1):
        print(f'== {i}/{len(order)} 变体 | variant {v}', flush=True)
        reps[v].append(run_once(a.route, a.backend, os.path.join(out, f'{i:02d}{v}'), picture_env(a.picture, a.backend, benv if v == 'A' else {}), hosts[v], a.cool))
    envinfo = environment(); by = {m: compare(reps, m) for m in metrics}; rows = [r for rr in by.values() for r in rr]
    holm(rows, family_size=ncmp)   # one family: every segment x metric of this regression
    for r in rows:
        if 'holm' in r: print(f"  {r['segment']:<10} {r['metric']}: {r['verdict']}, p {r['p']:.3f} → Holm {'ok' if r['holm'] else 'n.s.'}")
        else: print(f"  {r['segment']:<10} {r['metric']}: {r['verdict']}")
    slower = [r for r in rows if r.get('verdict') == 'B slower' and r.get('holm')]; rv = rep_verdict([r for v in reps.values() for r in v])
    unjudged = not_judged(rows, metrics, segs)
    dist = [f"{os.path.basename(r['dir'])}: " + '; '.join(x['what'] for x in r['disturbed']) for v in reps.values() for r in v if r.get('disturbed')]
    if dist: unjudged['disturbed'] = dist   # reps the desk still disturbed after their redos (run_once): not judged, never OK
    verdict = 'RED' if slower or rv == 'RED' else 'UNAVAILABLE' if unjudged else 'OK'
    if rv == 'OK' and not unjudged:
        for m, rr in by.items(): ledger_write(stamp, envinfo, f'{name}@{a.picture}', m, f'baseline {bname}', 'current', rr)
    spread = run_spread(reps, order)
    print_spread(spread)
    with open(os.path.join(out, 'regress.json'), 'w', encoding='utf-8') as f:
        json.dump(dict(route=name, picture=a.picture, hosts=hosts, sides=sides, order=order, verdict=verdict, not_judged=unjudged, rows=rows, environment=envinfo, reps=reps, run_spread=spread), f, ensure_ascii=False, indent=1)
    finish(out, a)
    gap = '; '.join(f"{m} ({', '.join(s)})" for m, s in unjudged.items() if m != 'disturbed')
    dgap = f"{len(dist)} runs disturbed ({'; '.join(dist)[:160]})" if dist else ''
    if verdict == 'UNAVAILABLE': print(f'⚪ BENCH-REGRESS {name}: not judged, ' + '; '.join(x for x in (dgap, f'incomplete measurements: {gap}' if gap else '') if x))
    else: print(f"BENCH-REGRESS {verdict} {name}: {len(slower)} significantly slower after Holm" + ''.join(f"\n  {r['segment']} {r['metric']} +{r['diff']}" for r in slower) + (f'\n  not judged: {gap}' if gap else '')
                + (f'\n  not judged: {dgap}' if dgap else ''))
    print('RESULT ' + json.dumps(dict(name='bench-regress', verdict=verdict, route=name, slower=[(r['segment'], r['metric'], r['diff']) for r in slower], not_judged=unjudged), ensure_ascii=False))
    return 1 if verdict == 'RED' else 3 if verdict == 'UNAVAILABLE' else 0


def not_judged(rows, metrics, segs):
    """The comparisons a regression asked for (every route segment x metric) that carry no p, by metric: too few runs had a value
    (present.* at a picture whose present is not measured, a segment missing from the data). An OK needs every one judged."""
    judged = {(r['segment'], r['metric']) for r in rows if isinstance(r.get('p'), (int, float))}
    want = segs or sorted({r['segment'] for r in rows}) or ['(no segment)']
    out = {m: [s for s in want if (s, m) not in judged] for m in metrics}
    return {m: s for m, s in out.items() if s}


def finish(folder, a):
    """Retain explicit reports and pinned evidence. Run housekeeping after all timed repetitions."""
    workspace_storage.finish_run(DM_ROOT, folder, keep=bool(getattr(a, 'keep', False) or getattr(a, 'out', None)))


def main(argv):
    global REDO
    ap = argparse.ArgumentParser(prog='bench.py', description='Fixed-route benchmarks over the control port (dm/verify/bench).')
    sub = ap.add_subparsers(dest='cmd', required=True)
    r = sub.add_parser('run'); r.add_argument('route'); r.add_argument('--backend', default='cli', choices=('cli', 'mac-app')); r.add_argument('--reps', type=int, default=3)
    r.add_argument('--env', action='append'); r.add_argument('--host'); r.add_argument('--out'); r.add_argument('--cool', type=float, default=120)
    r.add_argument('--mpt', action='store_true', help='also record metalperftrace listen (on-glass intervals, lateness, skipped frames) per run')
    r.add_argument('--keep', action='store_true', help='write .keep into the result folder so workspace_prune.py never takes it')
    b = sub.add_parser('ab'); b.add_argument('route'); b.add_argument('--backend', default='cli', choices=('cli', 'mac-app')); b.add_argument('--reps', type=int, default=6)
    b.add_argument('--a-env', default=''); b.add_argument('--b-env', default=''); b.add_argument('--a-host'); b.add_argument('--b-host'); b.add_argument('--metric', default='nvn_ms.p50', choices=METRICS)
    b.add_argument('--out'); b.add_argument('--cool', type=float, default=120); b.add_argument('--keep', action='store_true', help='write .keep into the result folder')
    s = sub.add_parser('show'); s.add_argument('file')
    s.add_argument('--metric', action='append', default=[], help='ab.json：按这些指标重比 A / B（可多给，或逗号分隔）| ab.json: compare A / B again on these metrics (repeat or comma-separate)')
    hr = sub.add_parser('headroom'); hr.add_argument('route'); hr.add_argument('--backend', default='cli', choices=('cli', 'mac-app')); hr.add_argument('--steps', default='0,2000,4000,6000,8000,10000,12000,14000,16000'); hr.add_argument('--picture', default='rec', choices=('rec', 'rect', 'conv', 'orig', 'rec75', 'rec75t', 'phone')); hr.add_argument('--env', action='append'); hr.add_argument('--host'); hr.add_argument('--cool', type=float, default=0)
    pr = sub.add_parser('profile'); pr.add_argument('route'); pr.add_argument('--backend', default='cli', choices=('cli', 'mac-app')); pr.add_argument('--ms', type=int, default=4)
    pr.add_argument('--top', type=int, default=8); pr.add_argument('--env', action='append'); pr.add_argument('--host'); pr.add_argument('--cool', type=float, default=120)
    bl = sub.add_parser('baseline'); bl.add_argument('op', choices=('save',)); bl.add_argument('--host'); bl.add_argument('--name', help='baseline folder name (default: the git revision)')
    rg = sub.add_parser('regress'); rg.add_argument('route'); rg.add_argument('--backend', default='cli', choices=('cli',), help='the kept host runs on the command-line host only'); rg.add_argument('--reps', type=int, default=6)
    rg.add_argument('--metrics', default='cpu_ms.p50,nvn_ms.p50,proc_cpu_ms.p50', help='comma-separated; gpu_ms is left out by default: on a fast Mac it is clock-scaled'); rg.add_argument('--cool', type=float, default=120); rg.add_argument('--keep', action='store_true', help='write .keep into the result folder')
    for sp in (hr, pr):
        sp.add_argument('--keep', action='store_true', help='pin the benchmark samples and screenshots')
    for sp in (r, b, pr, rg):
        sp.add_argument('--picture', default='rec', choices=('rec', 'rect', 'conv', 'orig', 'rec75', 'rec75t', 'phone'),
                        help="rec uses live Recommended on mac-app and a fixed 1440p reference on cli. orig keeps host defaults. See dm/tools/picture.py")
    for x in (r, b, pr, rg): x.add_argument('--redo', type=int, default=REDO, help=f'how many times a disturbed rep is redone in its slot before the benchmark is not judged (default {REDO})')
    a = ap.parse_args(argv)
    if a.cmd in ('run', 'ab', 'regress', 'headroom', 'profile'):
        if a.cmd == 'headroom':
            try: loads = [int(x) for x in a.steps.split(',')]
            except ValueError: ap.error('--steps needs comma-separated integers')
            if loads[0] < 0 or loads != sorted(set(loads)):
                ap.error('--steps needs strictly increasing nonnegative loads')
        if getattr(a, 'redo', 0) < 0: ap.error('--redo must be nonnegative')
        if getattr(a, 'reps', 1) < 1: ap.error('--reps must be positive')
        try: a.segments = route_segments(a.route)
        except (OSError, scenario.ScenarioError) as exc: ap.error(str(exc))
    REDO = getattr(a, 'redo', REDO)
    held = scenario.game_lock(__file__, argv, f"bench {a.cmd} {os.path.basename(getattr(a, 'route', ''))} ~{getattr(a, 'reps', 1) * (10 if a.cmd == 'headroom' else 2)} min", a.cmd in ('run', 'ab', 'profile', 'regress', 'headroom'))   # 开窗跑局先拿 Mac 游戏锁 | runs that open a window take the Mac game lock first
    if held is not None: return held
    if a.cmd == 'run': return cmd_run(a)
    if a.cmd == 'ab': return cmd_ab(a)
    if a.cmd == 'profile': return cmd_profile(a)
    if a.cmd == 'headroom': return cmd_headroom(a)
    if a.cmd == 'baseline': return cmd_baseline(a)
    if a.cmd == 'regress': return cmd_regress(a)
    with open(a.file, encoding='utf-8') as f: res = json.load(f)
    if res.get('verdict') and res['verdict'] != 'OK': print(f"Stored verdict {res['verdict']}. Partial data follows.")
    if 'sides' in res and 'reps' in res and 'order' in res:
        print_spread(run_spread(res['reps'], res['order']))
        # Retain the original comparison family and its correction.
        for row in res['rows']:
            print(f"  {row['segment']} {row['metric']}  {row['verdict']}  Holm {row.get('holm')}")
        return 0
    if res.get('schema') == 'bench-ab/1':
        print_spread(run_spread(res['reps'], res.get('order', '')))
        ms = [m for x in (a.metric or ['nvn_ms.p50,cpu_ms.p50,gpu_ms.p50,proc_cpu_ms.p50']) for m in x.split(',') if m]
        bad = [m for m in ms if m not in METRICS]
        if bad: print(f'🔴 不认识的指标 | unknown metrics: {bad}'); return 2
        for m in ms: compare(res['reps'], m)
        return 0
    show(res)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
