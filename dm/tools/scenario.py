#!/usr/bin/env python3
# 场景运行器：按场景文件（dm/verify/scenarios/*.scn）一步一步驱动游戏（控制口 dm/verify/control_port.md），每步等它生效再走下一步，末尾按检查项判 OK / RED。
# 场景文件是一行一步的文本，用的是触屏脚本的那套动作名（tap_ui、await_ui、walk_to、tap_unit、shot …），但不按时刻排，按顺序做；格式见 dm/verify/scenarios/README.md。
#   后端：cli（Mac 命令行宿主，缺省）、mac-app（玩家装的 Mac App，DM_APP_SUPPORT 隔开存档与日志）、ios-mac（Mac 上跑的 iOS 包，走日志端口）、device（真机：devicectl 拉起 + iproxy 转日志端口）
#   每个场景打「SCENARIO <名> OK|RED …」判定行（dmtest.py 认得），末行 RESULT {json}；结果目录里有 host.log、events.ndjson、port.log、steps.tsv 与截图
#   跑完都查一遍日志里的消毒器报告（SCN_DMHOST=dm/host/dmhost_asan 等，有就判红，汇总进 sanitizer.txt）；--metal-validation 开 Metal 校验层，消息汇总进 metal_validation.txt（lint 只汇总、不判红）
# Scenario runner: drives the game step by step from a scenario file (dm/verify/scenarios/*.scn) through the control port (dm/verify/control_port.md), waits for each step to take effect before the next, and judges OK / RED by the checks at the end.
# A scenario file is text with one step per line, using the touch script's action names (tap_ui, await_ui, walk_to, tap_unit, shot ...), but run in order instead of by time; the format is in dm/verify/scenarios/README.md.
#   Backends: cli (Mac command-line host, default), mac-app (the Mac App players install, saves and logs kept apart with DM_APP_SUPPORT), ios-mac (the iOS package running on a Mac, over the log port), device (real device: launched with devicectl, log port forwarded through iproxy)
#   Usage: scenario.py run <scenario file>... [--backend cli|mac-app|ios-mac|device] [--out dir] [--headless] [--metal-validation api|shader|all|lint] [--env K=V ...]
#          --env (repeatable, shell-quoted "K=V K2=V2" words) is merged into every scenario's env and wins over it
#          scenario.py check <scenario file>...   parse only, do not run (syntax / action names / arguments)
#   Each scenario prints a "SCENARIO <name> OK|RED ..." verdict line (dmtest.py understands it), last line RESULT {json}; the result directory holds host.log, events.ndjson, port.log, steps.tsv and the screenshots
#   Every run then checks the log for sanitizer reports (SCN_DMHOST=dm/host/dmhost_asan and the like; any report is red, summarized in sanitizer.txt); --metal-validation turns on the Metal validation layers, with the messages summarized in metal_validation.txt (lint only summarizes, never red)
import argparse
import datetime
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))
DM = os.path.normpath(os.path.join(HERE, '..'))
sys.path.insert(0, HERE)
import dmctl  # noqa: E402
import framecheck  # noqa: E402
import workspace_storage  # noqa: E402

DM_ROOT = os.environ.get('DM_ROOT') or os.path.expanduser('~/dm-work')
# 控制口命令的位置参数（其余用 名=值） | positional arguments of the control-port commands (the rest as name=value)
POS = {'press': ['keys', 'frames'], 'stick': ['x', 'y', 'frames'], 'tap': ['x', 'y', 'hold'], 'wheel': ['x', 'y', 'dy', 'precise', 'view'], 'drag': ['x0', 'y0', 'x1', 'y1', 'frames'], 'msg': ['spec'], 'world_tap': ['x', 'y'],
       'walk_to': ['x', 'y', 'timeout'], 'screenshot': ['path', 'frames'], 'ui_dump': ['want'], 'step': ['n'], 'save_now': ['timeout'],
       'tap_ui': ['name', 'timeout'], 'await_ui': ['name', 'timeout'], 'menu_pick': ['name', 'timeout'], 'use_unit': ['type', 'cls'], 'open': ['what'], 'back': [], 'key': ['name'], 'tap_unit': ['type', 'cls', 'timeout'], 'app': ['do'], 'quit': ['save'],
       'pause': [], 'resume': [], 'wait': [], 'dump': [], 'state': [], 'ping': [], 'mark': ['name'], 'crash': ['kind'], 'engine': [], 'lights': [], 'mem': ['at', 'len'], 'fault': ['op', 'point'], 'fe': ['line'], 'inputmode': [], 'kbm': [], 'live': ['do'],
       'warp': ['level'], 'spawn': ['cls', 'count'], 'c2s': ['hex'], 'names': ['path'], 'goto': ['where', 'timeout'], 'fight': ['cls', 'count', 'rounds']}
ALIAS = {'shot': 'screenshot', 'ui_click': 'menu_pick'}   # touch-script names; ui_click is menu_pick's first name
MACROS = ('enter_game', 'open_pause', 'close_pause', 'background', 'system_quit', 'swipe_away', 'menu_pick', 'use_unit', 'open', 'back', 'key', 'goto', 'fight')
# goto <stop | area id>: the control port's warp, then wait for the area. Stops by name: the five towns and the warp stops of the pipeline seed (pso_seed.WARPS)
TOWNS = {'a1_town': 1, 'a2_town': 40, 'a3_town': 75, 'a4_town': 103, 'a5_town': 109}


def warp_stops():
    import pso_seed   # noqa: PLC0415 -- it imports this module
    return {**TOWNS, **dict(pso_seed.WARPS)}


# Scheme-neutral steps (use_unit, open, back, menu_pick) are carried out through the run's control scheme: `scenario.py run --scheme pc|controller|touch`,
# else the first of the scenario's `schemes` header. A scenario without that header keeps its own env (DM_PC_MODE=1 = pc). A step a scheme cannot do yet
# ends the run as not judged for that scheme (⚪, exit 3), never RED; `only=<scheme>[,<scheme>]` on a step runs it in those schemes only
SCHEMES = ('pc', 'controller', 'touch')
OPEN_KEYS = {'pause': 'esc', 'inventory': 'i'}   # the PC bindings that open them
# PC keys by name: (Mac key code, Windows virtual key). On the Mac App a PC key goes through AppKit (the fe line, front_mac.m), elsewhere into the PC layer (kbm)
PC_KEYS = {'esc': (53, 27), 'return': (36, 13), 'space': (49, 32), 'i': (34, 73), 'c': (8, 67), 't': (17, 84), '1': (18, 49)}
LOCAL = ('expect', 'expect_no', 'expect_state', 'expect_live', 'sleep', 'log', 'remember', 'export_save', 'gpu_capture', 'expect_mem')
HEADER = ('name', 'save', 'env', 'timeout', 'window', 'requires', 'front', 'schemes')
CHECKS = ('no_red', 'no_red_log', 'saved', 'exit', 'event', 'no_event', 'actions', 'saves_valid', 'save_pairs', 'log_has', 'visible_frame')
LOG_HAS_KW = ('re', 'file', 'min', 'last')
BAD = ('red', 'fatal', 'crash', 'watchdog')


def game_lock(script, argv, what, needed):
    """开窗的跑局（带窗口的命令行宿主、Mac App 测试副本）先拿 Mac 游戏锁（dm/ios/tools/mlock.sh），免得和别的开窗跑局互相盖住、停帧。
    父进程已持锁（XT_LOCK_HELD=1，如 fork_gate.sh、gamelock.sh）或不开窗就返回 None、照常往下跑；否则在锁里把同一条命令重跑一遍，返回它的退出码。
    Runs that open a window (the windowed command-line host, the Mac App test copy) take the Mac game lock (dm/ios/tools/mlock.sh) first, so they do not cover each other and stall frames.
    Returns None (carry on as usual) when a parent already holds the lock (XT_LOCK_HELD=1, e.g. fork_gate.sh, gamelock.sh) or nothing opens a window; otherwise reruns the same command inside the lock and returns its exit code."""
    if not needed or os.environ.get('XT_LOCK_HELD') == '1': return None
    sh = 'source "$1" && mlock_acquire "$2" || exit 2; trap mlock_release EXIT; shift 2; "$@"'
    return subprocess.call(['bash', '-c', sh, 'game_lock', os.path.join(DM, 'ios', 'tools', 'mlock.sh'), what, sys.executable, os.path.abspath(script)] + list(argv))


class Unsupported(Exception):
    """A scheme-neutral step this run's control scheme cannot carry out yet: the run is not judged for that scheme."""


class ScenarioError(Exception):
    pass


def scn_env(env, run):
    """A scenario's env with {run} in a value replaced by the run folder (DM_TEST_PRESENT_SHOT=15:{run}/present.png). The cli and mac-app backends use it."""
    return {k: v.replace('{run}', run) if isinstance(v, str) else v for k, v in env.items()}


def value(v):
    return dmctl._value(v)   # noqa: SLF001 -- 同一套「true / 数 / 串」换算 | the same "true / number / string" conversion


def parse(path):
    """返回 (表头, 步骤, 检查)；步骤 = {op, args, kw, line, n}。 | Returns (header, steps, checks); a step = {op, args, kw, line, n}."""
    meta: dict[str, Any] = dict(name=os.path.splitext(os.path.basename(path))[0], save='warlock', env={}, timeout=300, window=1, requires=[], front='', schemes=[])
    steps: list[dict[str, Any]] = []; checks: list[dict[str, Any]] = []
    with open(path, encoding='utf-8') as fh: lines = fh.readlines()
    for n, raw in enumerate(lines, 1):
        try: tok = shlex.split(raw, comments=True)
        except ValueError as e: raise ScenarioError(f'{path}:{n}: {e}') from e
        if not tok: continue
        # 「try 步骤」：这一步不成只记一笔（STEP … try），场景接着走——浸泡这类长跑里，机器人的一次走路被怪堵住不该收掉整局（检查与心跳照旧严）
        # "try <step>": a failure of this step is only noted (STEP ... try) and the scenario goes on -- in long runs such as the soak, one bot walk blocked by monsters should not end the whole run (checks and heartbeats stay strict)
        soft = tok[0] == 'try' and len(tok) > 1
        if soft: tok = tok[1:]
        op, rest = ALIAS.get(tok[0], tok[0]), tok[1:]
        args = [t for t in rest if '=' not in t or t.startswith('=')]
        kw = dict(t.split('=', 1) for t in rest if '=' in t and not t.startswith('='))
        if op in HEADER:
            if op == 'env': meta['env'].update(kw)
            elif op == 'requires': meta['requires'] = args
            elif op == 'schemes':
                if not args or any(x not in SCHEMES for x in args): raise ScenarioError(f'{path}:{n}: schemes takes {", ".join(SCHEMES)}')
                meta['schemes'] = args
            elif op == 'front':   # front <why>: this scenario runs in front (DM_TEST_BGRUN=0), judged for disturbances and redone
                if not rest: raise ScenarioError(f'{path}:{n}: front needs a reason (visibility, focus, fullscreen, timing ...)')
                meta['front'] = ' '.join(rest)
            elif op in ('timeout', 'window'): meta[op] = int(args[0]) if args else meta[op]
            elif args: meta[op] = args[0]
            continue
        if op == 'check':
            if not args or args[0] not in CHECKS and not args[0].startswith('exit'): raise ScenarioError(f'{path}:{n}: unknown check {args[:1]} (known: {", ".join(CHECKS)})')
            if args[0] == 'log_has': log_has_parse(path, n, args[1:], kw)
            if args[0] == 'visible_frame' and (len(args) != 2 or kw or not re.fullmatch(r'[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,250}\.png', args[1])):
                raise ScenarioError(f'{path}:{n}: check visible_frame needs a PNG file name in the run directory')
            checks.append(dict(op=args[0], args=args[1:], kw=kw, line=raw.strip(), n=n)); continue
        if op not in POS and op not in MACROS and op not in LOCAL: raise ScenarioError(f'{path}:{n}: unknown step {op!r}')
        if op in POS or op == 'expect_mem':
            pos = POS['mem'] if op == 'expect_mem' else POS[op]
            if len(args) > len(pos): raise ScenarioError(f'{path}:{n}: {op} takes at most {len(pos)} positional arguments ({" ".join(pos)})')
            kw = {**dict(zip(pos, args, strict=False)), **kw}; args = []
        if op == 'expect_mem': expect_mem_parse(path, n, kw)
        if op in ('expect', 'expect_no') and not args: raise ScenarioError(f'{path}:{n}: {op} needs an event type')
        if op == 'expect_live' and (len(args) != 1 or not kw): raise ScenarioError(f'{path}:{n}: expect_live needs a hook (its name or number) and conditions (hits>=1 matched=0 …)')
        if op == 'goto' and not kw.get('where'): raise ScenarioError(f'{path}:{n}: goto needs a stop name or an area id')
        if op == 'sleep' and (not args or not re.fullmatch(r'[\d.]+', args[0])): raise ScenarioError(f'{path}:{n}: sleep needs seconds')
        if op == 'remember' and not args: raise ScenarioError(f'{path}:{n}: remember needs a state field')
        if op == 'export_save' and (not args or not re.fullmatch(r'[a-z0-9_]+', args[0])): raise ScenarioError(f'{path}:{n}: export_save needs a name of a-z 0-9 _')
        only = kw.pop('only', '').split(',') if 'only' in kw else []
        if any(x not in SCHEMES for x in only): raise ScenarioError(f'{path}:{n}: only= takes {", ".join(SCHEMES)}')
        steps.append(dict(op=op, args=args, kw=kw, line=raw.split('#')[0].strip(), n=n, soft=soft, only=only))
    if meta['front'] and 'DM_TEST_BGRUN' in meta['env']: raise ScenarioError(f'{path}: front and env DM_TEST_BGRUN contradict each other')
    return meta, steps, checks


def expect_mem_parse(path, n, kw):
    """expect_mem <at> [len] [chain=...] hex=<bytes> [timeout=5]: the read length is the byte count of hex. Without len the control port's mem
    reads 8 bytes, which a shorter hex could never equal, so a missing len becomes that count and a len that disagrees with hex is refused."""
    if not kw.get('at') or not re.fullmatch(r'(?:[0-9a-fA-F]{2})+', kw.get('hex', '')):
        raise ScenarioError(f'{path}:{n}: expect_mem needs <at> and hex=<bytes as an even number of hex digits>')
    nb = len(kw['hex']) // 2
    if nb > 4096: raise ScenarioError(f'{path}:{n}: expect_mem hex= holds {nb} bytes; the control port reads at most 4096')
    if 'len' not in kw: kw['len'] = str(nb)
    elif not re.fullmatch(r'\d+', kw['len']) or int(kw['len']) != nb:
        raise ScenarioError(f'{path}:{n}: expect_mem len {kw["len"]} does not match hex= ({nb} bytes); leave len out to read exactly the bytes of hex')


def log_has_parse(path, n, args, kw):
    """check log_has <regex> | re=<regex> [file=<run-relative file>] [min=1] [last=<regex>]: the regexes must compile; a regex holding = goes in re=.
    Refused: a positional regex together with re= (one would be ignored), min=0 (always passes), and last= with a min other than 1 (last= judges one line)."""
    bad = [k for k in kw if k not in LOG_HAS_KW]
    if bad: raise ScenarioError(f'{path}:{n}: log_has takes re= file= min= last= (got {bad[0]}=; a regex containing = goes in re="...")')
    if len(args) > 1: raise ScenarioError(f'{path}:{n}: log_has takes one regex (quote a regex with spaces)')
    if args and 're' in kw: raise ScenarioError(f'{path}:{n}: log_has takes the regex either as an argument or as re=, not both')
    rx = kw.get('re') or (args[0] if args else '')
    if not rx: raise ScenarioError(f'{path}:{n}: log_has needs a regex')
    for x in [rx] + ([kw['last']] if 'last' in kw else []):
        try: re.compile(x)
        except re.error as e: raise ScenarioError(f'{path}:{n}: log_has: bad regex {x!r}: {e}') from e
    if not re.fullmatch(r'\d+', kw.get('min', '1')): raise ScenarioError(f'{path}:{n}: log_has min= takes a whole number')
    if int(kw.get('min', '1')) < 1: raise ScenarioError(f'{path}:{n}: log_has min=0 always passes (use min=1 or more)')
    if 'last' in kw and int(kw.get('min', '1')) != 1: raise ScenarioError(f'{path}:{n}: log_has last= judges one line, so min= can only be 1')


# ---------- 前台与后台跑局 | Front and background runs ----------
# Windowed runs (cli with a window, mac-app, ios-mac) are background runs by default (DM_TEST_BGRUN=1: the game never takes the front, front_mac.m).
# A front run (the scenario's `front <why>` header, --front, or DM_TEST_BGRUN=0 from the caller, as bench.py sets) is judged for disturbances:
# something of the user's desk that changed what the game saw. A disturbed front run is redone, and after the redo bound reported "not judged" (exit 3)
REQUESTING = ('app', 'background', 'system_quit', 'swipe_away', 'fe')   # steps that ask for lifecycle / focus changes themselves
FS_GRACE = 3.0   # seconds of real full-screen transition (the Space switch) after a window event whose `full` changed
LAUNCH_S = 3.0   # a background run that comes to the front this soon after launch took it by itself


def disturbed(events, marks, ops, front, fs_at=()):
    """The disturbance detector, a pure function. events = the run's event stream; marks[i] = the event seq mark taken before step i + 1; ops[i] = its op;
    fs_at = DM_TEST_FULLSCREEN_AT times (scheduled real full-screen switches, for hosts without `window` events).
    Front run: disturbed by another app taking the front, a Space switch, display sleep, the session going inactive, a resign whose cause is not the run's own
    sheet or minimize, occlusion or minimize outside a step that asked for it (requesting steps and the step after them: the events arrive asynchronously),
    except the real full-screen switch (within FS_GRACE s of a window `full` change or a scheduled switch) and a Space switch during the launch (within LAUNCH_S
    s of the start, in the first step at the latest and before the run's first full-screen window: the previous front run's full-screen Space closing, measured 2026-11-04 at 0.17-0.23 s into
    11 back-to-back bench launches, while nothing measured has started); and by never getting the front before the first
    step ended. Background run: `desk front by=self` within LAUNCH_S s of launch or inside a requesting step's reach is the run taking the front (red);
    a later one is the user's own, only noted. Events after the quit started are consequences of it and are not judged.
    Returns dict(disturbed=[{t, step, what}], took_front=[...], front_by_user=[...])."""
    out: dict[str, list] = dict(disturbed=[], took_front=[], front_by_user=[])
    def step_of(seq): return sum(1 for m in marks if m < seq)   # 0 = launch, before the first step
    def requested(s): return s >= 1 and (ops[s - 1] in REQUESTING or (s >= 2 and ops[s - 2] in REQUESTING))
    t0 = next((e.get('t', 0) for e in events if e.get('ev') == 'start'), 0)
    fs_win = [(at - 0.5, at + FS_GRACE + 1) for at in fs_at]; prev_full = False
    for e in events:
        if e.get('ev') == 'window' and bool(e.get('full')) != prev_full: prev_full = bool(e.get('full')); fs_win.append((e.get('t', 0) - 0.5, e.get('t', 0) + FS_GRACE))
    def in_fs(t): return any(a <= t <= b for a, b in fs_win)
    first_full = min([e.get('t', 0) for e in events if e.get('ev') == 'window' and e.get('full')] + [at for at in fs_at] + [float('inf')])
    first_end = marks[1] if len(marks) > 1 else float('inf'); active = False
    for e in events:
        k, seq, t = e.get('ev'), e.get('seq', 0), e.get('t', 0)
        if k in ('quit', 'shutdown', 'exit'): break
        s = step_of(seq); emu = bool(e.get('emu'))
        hit = dict(t=t, step=s)
        if k == 'app' and e.get('state') == 'active' and not emu and seq <= first_end: active = True
        if not front:
            if k == 'desk' and e.get('what') == 'front':
                (out['took_front'] if t - t0 < LAUNCH_S or requested(s) else out['front_by_user']).append(dict(hit, what=f"desk front by {e.get('by')}"))
            continue
        what = None
        if k == 'desk' and e.get('what') in ('other_app', 'space', 'screens_sleep', 'session_off'):
            launch_space = e.get('what') == 'space' and s <= 1 and t < first_full and t - t0 < LAUNCH_S   # the launch: first step, first LAUNCH_S s, before full screen
            if not requested(s) and not (e.get('what') == 'space' and in_fs(t)) and not launch_space: what = f"desk {e.get('what')}" + (f" by {e['by']}" if e.get('by') else '')
        elif k == 'app' and not emu and e.get('state') == 'resign':
            if e.get('cause') not in ('sheet', 'minimize') and not requested(s): what = f"app resign cause={e.get('cause', '?')}"
        elif k == 'app' and not emu and e.get('state') in ('occluded', 'minimized'):
            if not requested(s) and not (e.get('state') == 'occluded' and in_fs(t)): what = f"app {e.get('state')}"
        if what: out['disturbed'].append(dict(hit, what=what))
    if front and ops and not active: out['disturbed'].append(dict(t=None, step=1, what='never active'))
    return out


def final_rc(codes):
    """The exit code of a set of scenarios: 1 when any is RED (or failed otherwise), else 3 when any was not judged, else 0. | RED wins over not judged."""
    return 1 if any(c not in (0, 3) for c in codes) else 3 if 3 in codes else 0


def fs_times(env):
    """DM_TEST_FULLSCREEN_AT=<s>[;<s>...]: the scheduled real full-screen switches of a front run."""
    out = []
    for q in str(env.get('DM_TEST_FULLSCREEN_AT') or '').split(';'):
        try: out.append(float(q))
        except ValueError: pass
    return tuple(out)


# ---------- 后端 | Backends ----------
SAVES = os.path.join(DM, 'verify', 'scenarios', 'saves')   # 生成存档的场景：saves/<名>.scn 导出 save_ref_<名> | scenarios that generate saves: saves/<name>.scn exports save_ref_<name>


def save_dir(name):
    return name if os.path.isabs(name) else os.path.join(DM_ROOT, 'data', 'switch', f'save_ref_{name}', '0000000000000001', '0')


def ensure_save(name, headless):
    """场景要的存档不在、又有同名的生成场景：先在命令行宿主上跑它（生成的存档留在本机工作区，不入库）。 | When the save a scenario needs is missing and a generator scenario of the same name exists: run it on the CLI host first (the generated save stays in the local workspace, never committed)."""
    if name in ('empty',) or os.path.isdir(save_dir(name)): return
    gen = os.path.join(SAVES, f'{name}.scn')
    if not os.path.exists(gen): return
    print(f'存档 save_ref_{name} 不在，先跑生成场景 | save_ref_{name} missing, running its generator: {os.path.relpath(gen, DM)}', flush=True)
    res, code = Runner(gen, 'cli', None, headless).go()
    if code or not os.path.isdir(save_dir(name)): raise ScenarioError(f'generator {os.path.basename(gen)} did not produce save_ref_{name}: {res.get("reason")}')


def prepare_save(meta, run):
    s = meta['save']
    dst = os.path.join(run, 'save')
    if s == 'empty': os.makedirs(dst, exist_ok=True); return dst
    src = save_dir(s)
    if not os.path.isdir(src): raise ScenarioError(f'save {s!r}: {src} not found (create it with dm/ios/tools/make_fixture.sh or name an existing save_ref_*)')
    shutil.copytree(src, dst)
    return dst


class CliBackend:
    """Mac 命令行宿主：控制端先占好监听口，宿主带 DM_CTL_PORT 连过来。 | Mac command-line host: the controller takes the listening socket first, and the host connects in with DM_CTL_PORT."""
    name = 'cli'

    def __init__(self, meta, run, headless):
        self.meta, self.run, self.headless, self.proc, self.log = meta, run, headless, None, None
        self.bgrun: str | None = None   # DM_TEST_BGRUN for this run (Runner.bgrun): '1' background, '0' front, None = not set (headless)

    def start(self):
        dmhost = os.environ.get('SCN_DMHOST')   # 另指一个宿主可执行文件（基准 A/B 比两个构建时用），不重编 | point at another host executable (benchmark A/B between two builds), without rebuilding
        if dmhost and not os.access(dmhost, os.X_OK): raise ScenarioError(f'SCN_DMHOST {dmhost} is not executable')
        if not dmhost:
            dmhost = os.path.join(DM, 'host', 'dmhost')
            if subprocess.run(['make', '-s', '-C', os.path.join(DM, 'host'), 'dmhost'], capture_output=True, check=False).returncode or not os.access(dmhost, os.X_OK):
                raise ScenarioError('host build failed (make -C dm/host dmhost)')
        # SCN_PRODUCT=<产物目录>：另指一份改写产物（比较改写变体，如画质档位），不动真产物；缺省 touch | SCN_PRODUCT=<output dir>: point at another rewrite output (to compare rewrite variants such as the quality level) without touching the real one; default touch
        out = os.environ.get('SCN_PRODUCT') or subprocess.run(['bash', os.path.join(DM, 'tools', 'product.sh'), 'path', 'touch'], capture_output=True, text=True, check=False).stdout.strip()
        if not out or not os.path.isdir(out): raise ScenarioError('no rewrite output: run ./setup.sh first' if not os.environ.get('SCN_PRODUCT') else f'SCN_PRODUCT {out} is not a directory')
        romfs = os.environ.get('DM_ROMFS') or os.path.join(DM_ROOT, 'data', 'switch', '3.4.95035', 'Update', 'RomFS')
        if not os.path.isdir(romfs): raise ScenarioError(f'no game resources at {romfs} (set DM_ROMFS)')
        os.makedirs(os.path.join(self.run, 'tmp'), exist_ok=True)
        srv, port = dmctl.bind()
        env = dict(os.environ, DM_ROMFS=romfs, DM_SAVE=prepare_save(self.meta, self.run), DM_TEMP=os.path.join(self.run, 'tmp'),
                   DM_MSL_DIR=os.environ.get('DM_MSL_DIR') or os.path.join(DM_ROOT, 'build', 'cache', 'metal_shader_cache'), DM_CTL_PORT=str(port),   # a given library folder wins (another chain, e.g. a source-form one)
                   DM_EVENTS=os.path.join(self.run, 'events.ndjson'), DM_WATCH=str(self.meta['timeout'] + 60), DM_CRASH_JSON=os.path.join(self.run, 'crash.json'))
        if self.bgrun is not None: env['DM_TEST_BGRUN'] = self.bgrun   # background (or front) test run: the scenario's own env below still wins
        if self.meta['window'] and not self.headless: env['DM_WINDOW'] = '1'
        env.update(scn_env(self.meta['env'], self.run))
        if env.get('DM_ROMFS_OVERLAY') == 'auto-mac':   # env DM_ROMFS_OVERLAY=auto-mac: the Mac App's overlay (DM_OVERLAY_MAC: Video tab, key caps, the PC interface set for DM_PC_MODE), about 25 s
            ov = os.path.join(self.run, 'romfs_overlay')
            if subprocess.run([sys.executable, os.path.join(DM, 'ios', 'tools', 'gen_romfs_overlay.py'), romfs, ov], capture_output=True, check=False, env=dict(os.environ, DM_OVERLAY_MAC='1')).returncode: raise ScenarioError('gen_romfs_overlay.py failed')
            env['DM_ROMFS_OVERLAY'] = ov
        if env.get('DM_ROMFS_OVERLAY') == 'auto':   # env DM_ROMFS_OVERLAY=auto：带上 iOS 包那份界面覆盖层（同 touchchain.sh；手柄 / 触屏切换、触屏页要它），生成约 3 秒 | env DM_ROMFS_OVERLAY=auto: bring the iOS package's UI overlay (as touchchain.sh; the controller / touch switch and touch pages need it), about 3 s to generate
            ov = os.path.join(self.run, 'romfs_overlay')
            if subprocess.run([sys.executable, os.path.join(DM, 'ios', 'tools', 'gen_romfs_overlay.py'), romfs, ov], capture_output=True, check=False).returncode: raise ScenarioError('gen_romfs_overlay.py failed')
            env['DM_ROMFS_OVERLAY'] = ov
        self.log = open(os.path.join(self.run, 'host.log'), 'wb')
        self.proc = subprocess.Popen([dmhost, out, 'main', 'sdk'], cwd=os.path.join(DM, 'host'), env=env, stdout=self.log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        try: return dmctl.Ctl(server=srv, connect_timeout=30, log=os.path.join(self.run, 'port.log'))
        except OSError as e: self.stop(); raise ScenarioError(f'host did not connect to the control port: {e}') from e

    def alive(self): return self.proc is not None and self.proc.poll() is None
    def pid(self): return self.proc.pid if self.alive() and self.proc else None
    def wait_exit(self, timeout):
        try: return self.proc.wait(timeout) if self.proc else None
        except subprocess.TimeoutExpired: return None
    def kill(self):
        if self.proc and self.proc.poll() is None: self.proc.kill(); self.proc.wait()
    def exit_code(self): return self.proc.returncode if self.proc else None
    def stop(self):
        self.kill()
        if self.log: self.log.close()
    def shot_path(self, p): return p if os.path.isabs(p) else os.path.join(self.run, p)
    def event_file(self): return os.path.join(self.run, 'events.ndjson')
    def log_file(self): return os.path.join(self.run, 'host.log')


class MacAppBackend(CliBackend):
    """Mac App（玩家装的那个包）：直接起包里的可执行文件当子进程，DM_APP_SUPPORT 指到结果目录里的 support/（存档副本、设置、日志都在那里，iCloud 不同步，
    玩家的存档与日志不动），DM_APP_ROMFS 给资源。测试用的包缺省是 $DM_ROOT/out/macapp_test/D2R Metal.app（没有就用 dm/tools/mac_app.sh 出一个；DM_MAC_APP 可另指）。
    The Mac App (the package players install): its executable runs directly as a child process, with DM_APP_SUPPORT pointing at support/ in the result directory (the save copy, settings and logs live there, iCloud does not sync,
    and the player's saves and logs are untouched). Launcher installs use their packaged paths. Development bundles use DM_APP_ROMFS.
    The test package defaults to $DM_ROOT/out/macapp_test/D2R Metal.app (made with dm/tools/mac_app.sh when missing; DM_MAC_APP points elsewhere)."""
    name = 'mac-app'

    def start(self):
        app = os.environ.get('DM_MAC_APP') or os.path.join(DM_ROOT, 'out', 'macapp_test', 'D2R Metal.app')
        if not os.path.isdir(app):
            print(f'出测试用的 Mac App | building the test Mac App: {app}', flush=True)
            p = subprocess.run(['bash', os.path.join(DM, 'tools', 'mac_app.sh'), os.path.dirname(app)], capture_output=True, text=True, check=False)
            if p.returncode or not os.path.isdir(app): raise ScenarioError('mac_app.sh failed: ' + (p.stdout + p.stderr).strip()[-300:])
        import plistlib   # noqa: PLC0415
        with open(os.path.join(app, 'Contents', 'Info.plist'), 'rb') as f: info = plistlib.load(f)
        exe = os.path.join(app, 'Contents', 'MacOS', info.get('CFBundleExecutable', ''))
        if not os.access(exe, os.X_OK): raise ScenarioError(f'no executable in {app}')
        sup = os.path.join(self.run, 'support'); os.makedirs(sup, exist_ok=True)
        save = prepare_save(self.meta, self.run); shutil.move(save, os.path.join(sup, 'save'))
        srv, port = dmctl.bind()
        env = {k: v for k, v in os.environ.items() if k not in ('DM_SAVE', 'DM_TEMP', 'DM_ROMFS', 'DM_ROOT')}
        env.update(DM_APP_SUPPORT=sup, DM_CTL_PORT=str(port), DM_EVENTS=os.path.join(self.run, 'events.ndjson'), DM_AUDIO='0', DM_WATCH=str(self.meta['timeout'] + 60),
                   DM_CRASH_JSON=os.path.join(self.run, 'crash.json'))
        if info.get('DMLauncherManaged'):
            # Match Play. Injecting a resource path bypassed the broken first-launch guide in 2.2.0.
            env.pop('DM_APP_ROMFS', None)
            env['DM_FROM_LAUNCHER'] = '1'
        else:
            env['DM_APP_ROMFS'] = env.get('DM_APP_ROMFS') or os.path.join(DM_ROOT, 'data', 'switch', '3.4.95035', 'Update')
        if self.bgrun is not None: env['DM_TEST_BGRUN'] = self.bgrun   # background (or front) test run: the scenario's own env below still wins
        env.update(scn_env(self.meta['env'], self.run))
        self.log = open(os.path.join(self.run, 'launch.log'), 'wb')
        self.proc = subprocess.Popen([exe], env=env, stdout=self.log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        try: return dmctl.Ctl(server=srv, connect_timeout=60, log=os.path.join(self.run, 'port.log'))
        except OSError as e: self.stop(); raise ScenarioError(f'the Mac App did not connect to the control port: {e}') from e

    def log_file(self): return os.path.join(self.run, 'support', 'Logs', 'host.log')


class LaunchBackend:
    """iOS 包（Mac 上的 ios-mac / 真机 device）：dm/ios/tools/scenario_launch.sh 一个会话一个进程（设备锁跟着它走），带着冒烟的那套守卫拉起，
    经日志端口控制；事件随日志（DM_EVENTS=log）。向它的标准输入发 alive / kill / stop，每条回一行。
    The iOS package (ios-mac on a Mac / device): dm/ios/tools/scenario_launch.sh is one process per session (the device lock belongs to it) and launches with the smoke tests' guards;
    control goes over the log port and events travel with the log (DM_EVENTS=log). alive / kill / stop are sent to its stdin, one reply line each."""

    def __init__(self, name, meta, run):
        self.name, self.meta, self.run, self.ended, self.p = name, meta, run, False, None
        self.bgrun: str | None = None

    def _ask(self, cmd, timeout=60):
        if not self.p or self.p.poll() is not None or not self.p.stdin or not self.p.stdout: return ''
        try: self.p.stdin.write(cmd + '\n'); self.p.stdin.flush()
        except OSError: return ''
        end = time.time() + timeout
        while time.time() < end:
            line = self.p.stdout.readline()
            if not line: return ''
            if line.strip() in ('yes', 'no', 'done') or line.startswith('unknown'): return line.strip()
            self.logf.write(line)
        return ''

    def start(self):
        env = dict(os.environ, SCN_RUN=self.run, SCN_SAVE=self.meta['save'], SCN_ENV=' '.join(f'{k}={v}' for k, v in self.meta['env'].items()))
        self.logf = open(os.path.join(self.run, 'launch.log'), 'a', encoding='utf-8')
        self.p = subprocess.Popen(['bash', os.path.join(DM, 'ios', 'tools', 'scenario_launch.sh'), self.name], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.logf, text=True, env=env)
        assert self.p.stdout is not None
        port, lines = None, []
        for line in self.p.stdout:   # 拿锁可能要排队：读到 PORT 或进程结束为止 | taking the lock may queue: read until PORT or the process ends
            self.logf.write(line); lines.append(line.strip())
            m = re.match(r'^PORT (\d+)$', line.strip())
            if m: port = int(m.group(1)); break
        if not port: self.stop(); raise ScenarioError(f'{self.name} launch failed: {lines[-1] if lines else "no output"} (see launch.log)')
        try:
            return dmctl.Ctl(port, connect_timeout=90, log=os.path.join(self.run, 'port.log'), forwarded=self.name == 'device')
        except (OSError, dmctl.CtlError) as exc:
            hint = ' Check USB and unlock the phone.' if self.name == 'device' else ''
            raise ScenarioError(f'{self.name} test port failed to connect. {exc}.{hint}') from exc

    def alive(self): return not self.ended and self._ask('alive', 30) == 'yes'
    def pid(self): return None   # iOS 包的 GPU 截帧走 Xcode | GPU capture of the iOS package goes through Xcode
    def wait_exit(self, timeout):
        end = time.time() + timeout
        while time.time() < end:
            if not self.alive(): self.ended = True; return 0
            time.sleep(0.5)
        return None
    def kill(self): self._ask('kill'); self.ended = True
    def exit_code(self): return 0 if self.ended else None
    def stop(self):
        if self.p and self.p.poll() is None:
            self._ask('stop', 60)
            try: self.p.wait(10)
            except subprocess.TimeoutExpired: self.p.kill()
        self.ended = True
    def shot_path(self, p): return p   # iOS：相对路径落在 App 的 Documents 下 | iOS: relative paths land under the App's Documents
    def event_file(self): return None
    def log_file(self): return os.path.join(self.run, 'port.log')   # 日志端口收下来的整份日志 | the whole log received over the log port


# ---------- 运行 | Running ----------
# --metal-validation 各档的环境（man MetalValidation）：api = 接口校验，错误记日志不断言、警告不报；lint = 再把警告（多余 / 没用上的状态设置等，性能上的提示）也记下来；
# shader = 着色器校验（管线现场插桩重编，每条约 0.15 秒，停顿阈值放宽到 300 秒），报到 stderr；all = api + shader
# Environment of each --metal-validation level (man MetalValidation): api = API validation, errors logged instead of asserting, warnings not reported; lint = also log the warnings (redundant / unused state settings and the like, performance hints);
# shader = shader validation (pipelines are instrumented and recompiled on the spot, about 0.15 s each, so the stall threshold is raised to 300 s), reported to stderr; all = api + shader
METAL_VALIDATION = {
    'api': dict(MTL_DEBUG_LAYER='1', MTL_DEBUG_LAYER_ERROR_MODE='nslog', MTL_DEBUG_LAYER_WARNING_MODE='ignore'),
    'lint': dict(MTL_DEBUG_LAYER='1', MTL_DEBUG_LAYER_ERROR_MODE='nslog', MTL_DEBUG_LAYER_WARNING_MODE='nslog'),
    'shader': dict(MTL_SHADER_VALIDATION='1', MTL_SHADER_VALIDATION_REPORT_TO_STDERR='1', DM_WATCH_STALL='300'),
}
METAL_VALIDATION['all'] = dict(METAL_VALIDATION['api'], **METAL_VALIDATION['shader'])


class Runner:
    def __init__(self, path, backend_name, out, headless, metal=None, extra_env=None):
        self.path = path
        self.meta, self.steps, self.checks = parse(path)
        self.thermal_guard = None
        self.graphics_inputs = None
        if self.meta['name'] in ('graphics_stress', 'graphics_soak'):
            from graphics_stress import ThermalGuard, graphics_inputs
            if backend_name == 'device':
                self.thermal_guard = ThermalGuard()
            inherited = {} if backend_name == 'device' else os.environ
            self.graphics_inputs = graphics_inputs({**inherited, **self.meta['env'], **(extra_env or {})}, metal)
        self.meta['env'].update(extra_env or {})   # run --env: the command line wins over the scenario's own env
        if self.meta['front'] and 'DM_TEST_BGRUN' in (extra_env or {}): raise ScenarioError(f'{path}: front and --env DM_TEST_BGRUN contradict each other')
        stamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
        self.run = out or os.path.join(DM_ROOT, 'run', 'scenario', f"{self.meta['name']}_{backend_name}_{stamp}_{os.getpid()}")
        os.makedirs(self.run, exist_ok=True)
        self.initial_frames = {c['args'][0]: framecheck.stamp(Path(self.run) / c['args'][0])
                               for c in self.checks if c['op'] == 'visible_frame'}
        self.backend = CliBackend(self.meta, self.run, headless) if backend_name == 'cli' else MacAppBackend(self.meta, self.run, headless) if backend_name == 'mac-app' else LaunchBackend(backend_name, self.meta, self.run)
        # Windowed runs are background runs unless they run in front: the `front` header, then the scenario's own env, then DM_TEST_BGRUN from the caller
        # (--front, bench.py), else 1. ios-mac always runs in front: the iOS package on the Mac takes the front even when launched with open -g (measured:
        # UserInteractiveFocal 0.5 s after launch, scene active), so its runs are front runs, judged for disturbances. Headless and device runs set nothing.
        # A capture of the presented picture (DM_TEST_PRESENT_SHOT: picture analysis, README images) is a front run too, as performance measurements are
        # (bench.py): the user's rule is that those see the real game window, in front and in real full screen, never the emulated one
        self.windowed = backend_name == 'mac-app' or backend_name == 'ios-mac' or (backend_name == 'cli' and bool(self.meta['window']) and not headless)
        capture = 'DM_TEST_PRESENT_SHOT' in self.meta['env']
        self.bgrun = None if not self.windowed else '0' if self.meta['front'] or backend_name == 'ios-mac' or capture else str(self.meta['env']['DM_TEST_BGRUN']) if 'DM_TEST_BGRUN' in self.meta['env'] \
            else os.environ['DM_TEST_BGRUN'] if os.environ.get('DM_TEST_BGRUN') in ('0', '1') else '1'
        self.front = self.bgrun == '0'
        # The control scheme of the scheme-neutral steps: --scheme (SCN_SCHEME), else the first of the scenario's `schemes`; pc runs with the PC interface set
        self.scheme = os.environ.get('SCN_SCHEME') or (self.meta['schemes'][0] if self.meta['schemes'] else None)
        if self.scheme == 'pc': self.meta['env'].setdefault('DM_PC_MODE', '1')
        self.backend.bgrun = self.bgrun
        self.marks: list[int] = []   # the event seq mark before each step (the disturbance detector's step ranges)
        if any(st['op'] == 'gpu_capture' for st in self.steps): self.meta['env'].setdefault('MTL_CAPTURE_ENABLED', '1')   # 进程得带它起才截得了帧 | the process must start with it to be capturable
        self.metal = metal
        for k, v in METAL_VALIDATION.get(metal or '', {}).items(): self.meta['env'].setdefault(k, v)
        self.on_started: Callable[[Any], None] | None = None   # 回调（后端）：连上之后、第一步之前调，基准测试用它挂系统读数 | callback(backend): called after connecting and before the first step; benchmarks attach system readings with it
        self.c: dmctl.Ctl | None = None; self.prev_mark = -1; self.records: list[dict[str, Any]] = []
        self.snapped = False   # 红时的引擎快照只取一次（engine.json） | the engine snapshot on red is taken once (engine.json)
        self.vars: dict[str, Any] = {}   # remember 记下的值，后面的值里写 $名 或 $名+N / $名-N 引用 | values kept by remember, referenced later as $name or $name+N / $name-N

    @property
    def cc(self) -> dmctl.Ctl:   # 步骤里用：这时一定已连上 | used inside steps: always connected by then
        assert self.c is not None
        return self.c

    def say(self, line):   # a front attempt's lines carry a '· ' prefix: only the judged attempt's verdict line is printed bare (run_scenario), so dmtest.py counts it once
        print(('· ' if self.front else '') + line, flush=True)

    # 步骤 | steps
    def ctl(self, cmdname, **kw):   # 参数可能就叫 name（mark、tap_ui）：命令名用别的名字 | an argument may be called name (mark, tap_ui): the command name uses another name
        if cmdname in ('screenshot', 'names') and 'path' in kw: kw['path'] = self.backend.shot_path(kw['path'])
        raw = ('at', 'chain', 'write') if cmdname == 'mem' else ('at', 'cap', 'filt', 'name', 'hook', 'file', 'chain', 'watch', 'type', 'mode', 'act', 'ret', 'set', 'retval', 'names') if cmdname == 'live' else ()   # hex text: write=03 must not become the number 3; a live hook's spec stays text
        args: dict[str, Any] = {k: v if k in raw else value(v) if not isinstance(v, (int, float, bool)) else v for k, v in kw.items()}
        return self.cc.cmd(cmdname, reply_timeout=float(kw.get('timeout', 0) or 0) + 120, **args)

    def expect(self, ev, kw, after):
        kw = dict(kw); t = float(kw.pop('timeout', 30))
        return self.cc.wait_for(ev, timeout=t, after=after, **{k: value(v) for k, v in kw.items()})

    @staticmethod
    def conds(kw):   # 名=值；名 后面可带 > < >= <= ! ~（如 hp>=1 写成 hp>=1 也行；panels~=HUDPanel = 列表里有 / 串里含） | name=value; the name may end in > < >= <= ! ~ (hp>=1 works as written; panels~=HUDPanel = the list holds it / the string contains it)
        out = []
        for k, v in kw.items():
            m = re.fullmatch(r'(\w+)([<>!~]?)', k)
            if not m: raise ScenarioError(f'bad condition {k}={v}')
            out.append((m.group(1), m.group(2) + '=' if m.group(2) in ('<', '>', '!', '~') else '=', value(v) if isinstance(v, str) else v))
        return out

    @staticmethod
    def cond_ok(st, f, op, v):
        x = st.get(f)
        if op == '~=': return isinstance(x, (list, str)) and (str(v) in x if isinstance(x, str) else any(str(i) == str(v) for i in x))
        if op == '=': return x == v or str(x) == str(v)
        if op == '!=': return x != v and str(x) != str(v)
        try: return x >= v if op == '>=' else x <= v
        except TypeError: return False

    def expect_state(self, kw):
        kw = dict(kw); t = float(kw.pop('timeout', 5)); conds = self.conds(kw)
        end = time.time() + t
        while True:
            last = self.cc.cmd('state')
            bad = [f'{f}{op}{v} (is {last.get(f)!r})' for f, op, v in conds if not self.cond_ok(last, f, op, v)]
            if not bad: return last
            if time.time() > end: raise ScenarioError('state: ' + '; '.join(bad))
            time.sleep(0.2)

    def live_hook(self, who):
        """One live hook's counters by its name or number (live do=list, page by page): hits, matched, recorded, dropped, acted, armed."""
        frm = 0
        while True:
            page: dict[str, Any] = {'from': frm}
            r = self.cc.cmd('live', do='list', **page); lst = r.get('list') or []
            for h in lst:
                if str(h.get('hook')) == str(who) or h.get('name') == who: return {'acted': 0, **h}
            frm += len(lst)
            if not lst or frm >= int(r.get('hooks', 0)): return None

    def expect_live(self, who, kw):
        """expect_live <hook> hits>=1 matched=0 … [timeout=5]: a standing check on what the game's code did (a function ran, never ran, ran N times)."""
        kw = dict(kw); t = float(kw.pop('timeout', 5)); conds = self.conds(kw); end = time.time() + t
        while True:
            h = self.live_hook(who)
            if h is None: raise ScenarioError(f'no live hook {who!r} (armed with live do=add name=… or DM_LIVE_HOOKS)')
            bad = [f'{f}{op}{v} (is {h.get(f)!r})' for f, op, v in conds if not self.cond_ok(h, f, op, v)]
            if not bad: return {k: h[k] for k in ('hook', 'name', 'hits', 'matched', 'recorded', 'acted') if k in h}
            if time.time() > end: raise ScenarioError(f'live hook {who}: ' + '; '.join(bad))
            time.sleep(0.2)

    def macro(self, op, kw):
        if op == 'enter_game':
            st = self.cc.cmd('state')
            if st.get('in_game'): return 'already in a game'
            self.cc.wait_for('main_menu', timeout=float(kw.get('timeout', 120)))
            if 'CharacterSelectPanel' not in (self.cc.cmd('state').get('panels') or []):   # 「保存并退出」后前端直接回到选角页：那时不按 X | after "Save and Exit" the front end returns straight to character select: no X then
                m = self.cc.mark(); self.ctl('press', keys='X')
                self.cc.wait_for('panel', timeout=30, after=m, act='OpenPanel', name='CharacterSelectPanel')
            time.sleep(1)
            m = self.cc.mark(); self.ctl('msg', spec=f"CharacterSelect:LoadCharacter:{kw.get('slot', 0)}")
            self.cc.wait_for('game_enter', timeout=60, after=m); self.cc.wait_for('loading_done', timeout=120, after=m)
            return 'in game'
        if op == 'goto':   # goto <stop | area id> [timeout=40] [settle=3]: warp, wait until the hero is in the area, then let it load and settle
            w = str(kw.get('where', '')); lv = int(w) if w.isdigit() else warp_stops().get(w)
            if not lv: raise ScenarioError(f'goto: {w!r} is neither an area id nor a stop ({", ".join(sorted(warp_stops()))})')
            if self.cc.cmd('state').get('area') == lv: return f'already in area {lv}'
            self.ctl('warp', level=lv); self.expect_state({'area': lv, 'timeout': kw.get('timeout', 40)}); time.sleep(float(kw.get('settle', 3)))
            return f'area {lv}'
        if op == 'fight':   # fight [cls=19[,5,…]] [count=2] [rounds=6] [pace=1.5] [retreat=50] [skill=X[,Y,…]]: monsters spawned by the hero, then each round a tap on one of them (walk up and attack)
            # and, with skill=, a press of those controller buttons (the skills bound to them). Several classes: count of each. It stops when none is left on
            # screen, or when the hero's life is at or under retreat % (a dead hero ends the session at the next act change; DM_TEST_KEEP_LIFE=1 avoids that)
            classes = [int(c) for c in str(kw.get('cls', 19)).split(',')]; skills = [b for b in str(kw.get('skill', '')).split(',') if b]; hits = casts = 0
            for i, cls in enumerate(classes): self.ctl('spawn', cls=cls, count=int(kw.get('count', 2)), dx=int(kw.get('dx', 5)) - 3 * i, dy=int(kw.get('dy', 3)) + 2 * i)
            time.sleep(1)
            for n in range(int(kw.get('rounds', 6))):
                st = self.cc.cmd('state')
                if st.get('dead') or st.get('hp', 0) * 100 <= st.get('hp_max', 1) * float(kw.get('retreat', 50)): return f"{hits} attacks, {casts} skill presses, stopped at life {st.get('hp')}/{st.get('hp_max')}"
                found = False
                for cls in classes[n % len(classes):] + classes[:n % len(classes)]:
                    try: self.ctl('tap_unit', type=1, cls=cls, timeout=3); hits += 1; found = True; break
                    except dmctl.CtlError: continue
                if not found: break
                time.sleep(float(kw.get('pace', 1.5)))
                if skills: self.ctl('press', keys=skills[n % len(skills)], frames=12); casts += 1; time.sleep(0.5)
            return f'{hits} attacks' + (f', {casts} skill presses' if skills else '')
        if op == 'open_pause':   # 局内 ＋ 开总面板，暂停页在默认页签左边第三个 | in a game + opens the combined panel; the pause page is the third tab left of the default
            m = self.cc.mark(); self.ctl('press', keys='PLUS')
            self.cc.wait_for('panel', timeout=10, after=m, act='OpenPanel', name='UISwitcher')
            for _ in range(3): self.ctl('press', keys='L')
            self.cc.wait_for('pause_open', timeout=10, after=m)
            return 'pause menu open'
        if op == 'menu_pick':   # menu_pick <widget>@<panel>: a widget picked through the run's scheme (pc: the PC mouse clicks its centre; touch: a tap)
            at = self.ctl('await_ui', name=kw['name'], timeout=kw.get('timeout', 10))
            if self.scheme_name() == 'controller': raise Unsupported('menu_pick: moving the controller focus to a named widget is not written yet')
            if self.scheme_name() == 'touch': self.ctl('tap_ui', name=kw['name'], timeout=kw.get('timeout', 10)); return f"tapped {kw['name']}"
            for up in (0, 1): self.ctl('kbm', btn='left', x=at['x'], y=at['y'], up=up)
            return f"clicked {kw['name']} at {at['x']:.3f},{at['y']:.3f}"
        if op == 'use_unit':   # use_unit <type> <cls> [btn=left|right] [hold=<s>]: use a unit through the run's scheme
            if self.scheme_name() == 'controller' and kw.get('btn', 'left') != 'left': raise Unsupported('use_unit btn=right: the controller casts at its own target, not at a unit picked by the test')
            if self.scheme_name() == 'pc' and self.backend.name == 'mac-app' and kw.get('btn', 'left') == 'left':   # the Mac App: real mouse events through AppKit (front_mac.m fe unit / unith)
                self.ctl('fe', line=f"0 {'unith' if float(kw.get('hold', 0)) else 'unit'} {kw['type']},{kw['cls']}"); return 'mouse on the unit (AppKit events)'
            q = {k: kw[k] for k in ('type', 'cls', 'btn', 'hold', 'timeout') if k in kw}   # elsewhere the host does it (dm_ctl_cmds.c act)
            return {k: v for k, v in self.ctl('act', do='use_unit', **q).items() if k not in ('id', 'cmd', 'ok')}
        if op == 'open':   # open pause|inventory: pc: the PC binding (Esc / I); controller and touch: the console way (+, then the pause tab for pause)
            what = kw.get('what')
            if what not in OPEN_KEYS: raise ScenarioError(f"open takes {', '.join(OPEN_KEYS)}")
            if self.scheme_name() == 'pc': return self.pc_key(OPEN_KEYS[what])
            if what == 'pause': return self.macro('open_pause', {})
            m = self.cc.mark(); self.ctl('press', keys='PLUS')
            self.cc.wait_for('panel', timeout=10, after=m, act='OpenPanel', name='PlayerInventoryExpansionLayout'); return 'inventory open'
        if op == 'back':   # back: pc: Esc; controller and touch: B (the touch close button sends the same B)
            if self.scheme_name() == 'pc': return self.pc_key('esc')
            self.ctl('press', keys='B'); return 'B'
        if op == 'key':   # key <name>: a PC key (PC_KEYS); only the pc scheme has a keyboard
            if self.scheme_name() != 'pc': raise Unsupported(f"key {kw.get('name')}: only the pc scheme has a keyboard (give the step only=pc)")
            return self.pc_key(kw.get('name', ''))
        if op == 'close_pause':
            m = self.cc.mark(); self.ctl('press', keys='B')
            self.cc.wait_for('panel', timeout=10, after=m, act='ClosePanel', name='UISwitcher')
            return 'closed'
        if op == 'background':   # 回来以前台事件为准：Mac 是 restored（还原），iOS 是 active（激活） | back means the foreground event: restored on the Mac, active on iOS
            self.ctl('app', do='background'); time.sleep(float(kw.get('for', 3)))
            m = self.cc.mark(); self.ctl('app', do='foreground')
            end = time.time() + 15
            while not any(e['ev'] == 'app' and e.get('state') in ('restored', 'active') and e.get('seq', 0) > m for e in list(self.cc.events)):
                if time.time() > end: raise ScenarioError('no foreground event (app state=restored / active) within 15 s')
                time.sleep(0.1)
            return 'background and back'
        if op == 'system_quit':
            self.ctl('app', do='terminate')
            code = self.backend.wait_exit(float(kw.get('timeout', 15)))
            if code is None: raise ScenarioError('process still running after terminate')
            return f'exited {code}'
        if op == 'swipe_away':   # 失活后直接杀进程（同在多任务界面划掉） | resign active, then kill the process outright (as swiping it away in the app switcher)
            self.ctl('app', do='resign') if self.backend.name != 'cli' else None
            time.sleep(float(kw.get('after', 0.5))); self.backend.kill()
            return 'killed'
        raise ScenarioError(f'unknown macro {op}')

    def pc_key(self, name):
        if name not in PC_KEYS: raise ScenarioError(f"unknown PC key {name!r} (known: {', '.join(PC_KEYS)})")
        mac, vk = PC_KEYS[name]
        if self.backend.name == 'mac-app': self.ctl('fe', line=f'0 key {mac}'); return f'{name} (AppKit)'
        self.ctl('kbm', key=vk); return f'{name} (PC layer)'

    def scheme_name(self):
        """The scheme the scheme-neutral steps use: the run's, else pc when the scenario's env asks for the PC set, else controller."""
        return self.scheme or ('pc' if str(self.meta['env'].get('DM_PC_MODE', '')) == '1' else 'controller')

    def subst(self, v):
        if not isinstance(v, str) or '$' not in v: return v
        m = re.fullmatch(r'\$(\w+)([+-]\d+(?:\.\d+)?)?', v)
        if not m or m.group(1) not in self.vars: raise ScenarioError(f'unknown variable in {v!r} (set it with remember)')
        x = self.vars[m.group(1)]
        return x + value(m.group(2)) if m.group(2) else x

    def do(self, st):
        op, kw = st['op'], {k: self.subst(v) for k, v in st['kw'].items()}
        if op in MACROS: return self.macro(op, kw)
        if op in POS: r = self.ctl(op, **kw); return {k: v for k, v in r.items() if k not in ('id', 'cmd', 'ok')}
        if op == 'expect': return self.expect(st['args'][0], kw, self.prev_mark)
        if op == 'expect_no':
            kw = dict(kw); t = float(kw.pop('for', kw.pop('timeout', 3)))
            try: e = self.cc.wait_for(st['args'][0], timeout=t, after=self.prev_mark, **{k: value(v) for k, v in kw.items()})
            except TimeoutError: return 'not seen'
            raise ScenarioError(f'unexpected event: {json.dumps(e, ensure_ascii=False)}')
        if op == 'expect_state': return self.expect_state(kw)
        if op == 'expect_live': return self.expect_live(st['args'][0], kw)
        if op == 'expect_mem':   # expect_mem <at> [len] [chain=...] hex=<bytes> [timeout=5]: polls the control port's mem until the bytes read are these
            # an error reply (a null pointer on the chain before the object exists, main not loaded yet) is polled again too; the last one is reported at the timeout
            want = str(kw['hex']).lower(); t = float(kw.get('timeout', 5)); q = {k: kw[k] for k in ('at', 'len', 'chain') if k in kw}
            end = time.time() + t
            while True:
                try: got = str(self.ctl('mem', **q).get('hex', '')).lower()
                except dmctl.CtlError as e: got = f'error reply ({e})'
                if got == want: return f"{q['at']}: {got}"
                if time.time() > end: raise ScenarioError(f"{q['at']}: {got} (want {want})")
                time.sleep(0.2)
        if op == 'sleep': time.sleep(float(st['args'][0])); return None
        if op == 'gpu_capture':   # gpu_capture [frames=1] [path=frame.gputrace] [keep=1]：截 GPU 帧（gpucapture，只 cli / mac-app），结果带 gpudebug 的摘要 | capture GPU frames (gpucapture, cli / mac-app only); the result carries the gpudebug summary
            pid = self.backend.pid()
            if not pid: raise ScenarioError('gpu_capture needs the cli or mac-app backend')
            import gpucap   # noqa: PLC0415
            out = self.backend.shot_path(kw.get('path', 'frame.gputrace'))
            cap = gpucap.capture(pid, int(kw.get('frames', 1)), out, False)
            if not cap['ok']: raise ScenarioError(f"gpucapture failed: {cap['error']}")
            sm = gpucap.summary(out)
            kept = str(kw.get('keep', '0')) == '1'   # 一帧约 4 GB：缺省只留摘要，keep=1 才留截帧文件 | about 4 GB per frame: by default only the summary is kept, keep=1 keeps the capture file
            if not kept: shutil.rmtree(out, ignore_errors=True)
            return dict(path=out if kept else None, mb=round(cap['bytes'] / 1e6, 1), **{k: sm.get(k) for k in ('command_buffers', 'encoders', 'draws', 'dispatches')})
        if op == 'export_save':   # export_save 名 [overwrite=1]：存盘并等提交，把这局已提交的存档拷成 save_ref_<名>（只命令行宿主） | export_save name [overwrite=1]: save and wait for the commit, then copy this run's committed save to save_ref_<name> (CLI host only)
            if self.backend.name not in ('cli', 'mac-app'): raise ScenarioError('export_save works on the cli / mac-app backends only (the iOS backends use saves bundled at build time)')
            src_save = os.path.join(self.run, 'support', 'save') if self.backend.name == 'mac-app' else os.path.join(self.run, 'save')
            name = st['args'][0]; dst = save_dir(name)
            if name == 'warlock' or (os.path.exists(dst) and str(kw.get('overwrite', '0')) != '1'): raise ScenarioError(f'save_ref_{name} exists (overwrite=1 to replace; warlock is never replaced)')
            self.ctl('save_now', timeout=8)
            tmp = dst + f'.tmp{os.getpid()}'; shutil.rmtree(tmp, ignore_errors=True)
            shutil.copytree(src_save, tmp)
            shutil.rmtree(dst, ignore_errors=True); os.makedirs(os.path.dirname(dst), exist_ok=True); os.rename(tmp, dst)
            return f'save_ref_{name} written'
        if op == 'remember':   # remember 字段 [as=名]：把 state 的这个字段记下来 | remember field [as=name]: keep this state field
            f = st['args'][0] if st['args'] else ''
            m = re.fullmatch(r'live:([^.]+)\.(\w+)', f)   # remember live:<hook>.<counter> [as=name]: a live hook's counter (hits, matched, recorded, acted)
            if m:
                h = self.live_hook(m.group(1))
                if h is None or m.group(2) not in h: raise ScenarioError(f'no live hook counter {f!r}')
                self.vars[kw.get('as', m.group(1))] = h[m.group(2)]; return f"{kw.get('as', m.group(1))} = {h[m.group(2)]!r}"
            st_now = self.cc.cmd('state')
            if f not in st_now: raise ScenarioError(f'state has no field {f!r}')
            self.vars[kw.get('as', f)] = st_now[f]; return f"{kw.get('as', f)} = {st_now[f]!r}"
        if op == 'log': self.say('  # ' + ' '.join(st['args'])); return None
        raise ScenarioError(f'unknown step {op}')

    def events(self):
        f = self.backend.event_file()
        if f and os.path.exists(f):
            import dmevents   # noqa: PLC0415
            return dmevents.load(f)
        return list(self.c.events) if self.c else []

    def final_checks(self):
        evs, out = self.events(), []
        for ck in self.checks:
            op, ok, why = ck['op'], True, ''
            if op == 'no_red':
                allow = set(ck['kw'].get('allow', '').split(',')) - {''}
                bad = [e for e in evs if e['ev'] in BAD and e.get('code') not in allow]
                ok = not bad; why = json.dumps(bad[0], ensure_ascii=False)[:200] if bad else f'{len(evs)} events, none red'
            elif op == 'no_red_log':   # 日志里的红标行（含不经 LOG 的 plog 等，事件流看不到）；allow = 放行的正则 | red-marker lines in the log (including plog and others that bypass LOG, which the event stream does not see); allow = a regex to let through
                sys.path.insert(0, os.path.join(DM, 'verify')); import assertlib   # noqa: PLC0415  # pyright: ignore[reportMissingImports]
                log = self.backend.log_file()
                bad = assertlib.logred(log, [ck['kw']['allow']] if ck['kw'].get('allow') else []) if os.path.exists(log) else [(0, f'no log {os.path.basename(log)}')]
                ok = not bad; why = f'{bad[0][0]}: {bad[0][1][:160]}' if bad else f'no red lines in {os.path.basename(log)}'
            elif op == 'saved':
                n = sum(1 for e in evs if e['ev'] == 'save' and e.get('result') == 'commit'); ok = n > 0; why = f'{n} save commits'
            elif op.startswith('exit'):
                want = int(ck['kw'].get('exit', ck['args'][0] if ck['args'] else 0) if op == 'exit' else op.split('=', 1)[1])
                code = self.backend.exit_code(); ok = code == want; why = f'exit code {code} (want {want})'
            elif op == 'actions':   # actions seq=back,select：手柄动作（begin）按这个先后出现过（中间可夹别的；名字或号） | actions seq=back,select: these controller actions (begin) happened in this order (others may come between; names or numbers)
                want = [w for w in str(ck['kw'].get('seq', '')).split(',') if w]; got = [e for e in evs if e['ev'] == 'action' and e.get('phase') == 'begin']; k = 0
                for e in got:
                    if k < len(want) and want[k] in (str(e.get('name')), str(e.get('id'))): k += 1
                ok = bool(want) and k == len(want); why = f"{k}/{len(want)} in order among {len(got)} actions: " + ','.join(str(e.get('name') or e.get('id')) for e in got[-12:])
            elif op == 'saves_valid':
                ok, why = self.saves_valid()
            elif op == 'save_pairs':   # 宿主每请一次存盘（save_request）到下一次请求之间至少两次提交（角色 + 共享箱） | each host save request (save_request) is followed by at least two commits (character + shared stash) before the next request
                req = [i for i, e in enumerate(evs) if e['ev'] == 'save_request']; short = []
                for j, i in enumerate(req):
                    end = req[j + 1] if j + 1 < len(req) else len(evs)
                    n = sum(1 for e in evs[i:end] if e['ev'] == 'save' and e.get('result') == 'commit')
                    if n < 2: short.append(f"request at t={evs[i].get('t')}: {n} commits")
                ok = bool(req) and not short; why = f'{len(req)} requests' + (f"; {'; '.join(short[:3])}" if short else ', each with 2+ commits')
            elif op == 'log_has':
                ok, why = self.log_has(ck)
            elif op == 'visible_frame':
                name = ck['args'][0]
                ok, why = framecheck.check(Path(self.run) / name, self.initial_frames[name])
            elif op in ('event', 'no_event'):
                ev = ck['args'][0] if ck['args'] else ''
                hit = [e for e in evs if e['ev'] == ev and all(e.get(k) == value(v) or str(e.get(k)) == v for k, v in ck['kw'].items())]
                ok = bool(hit) if op == 'event' else not hit; why = f'{len(hit)} matching {ev} events'
            out.append(dict(check=ck['line'], ok=ok, detail=why))
            self.say(f"CHECK {'✓' if ok else '✗'} {ck['line']} — {why}")
        return out

    def log_has(self, ck):
        """Lines of the game log (or of file=, relative to the run folder) matching the regex: at least min= (default 1). With last=, only the
        last line matching last= is judged (1 when it matches the regex, else 0), so a final state is checked rather than any earlier one."""
        kw = ck['kw']; rx = kw.get('re') or ck['args'][0]; want = int(kw.get('min', 1))
        f = os.path.join(self.run, kw['file']) if kw.get('file') else (self.backend.log_file() if hasattr(self.backend, 'log_file') else '')
        name = kw.get('file') or os.path.basename(f or 'log')
        if not f or not os.path.exists(f): return False, f'no file {name}'
        with open(f, encoding='utf-8', errors='replace') as fh: lines = fh.read().splitlines()
        if 'last' in kw:
            hits = [ln for ln in lines if re.search(kw['last'], ln)]
            if not hits: return False, f'no line matches /{kw["last"]}/ in {name}'
            n = 1 if re.search(rx, hits[-1]) else 0
            return n >= want, f'last /{kw["last"]}/ line: {hits[-1].strip()[:160]}'
        n = sum(1 for ln in lines if re.search(rx, ln))
        return n >= want, f'{n} lines match /{rx}/ in {name} (want >= {want})'

    def save_root(self):   # 这一局已提交的存档目录（只 cli / mac-app 拿得到） | this run's committed save directory (only reachable on cli / mac-app)
        if self.backend.name == 'cli': return os.path.join(self.run, 'save')
        if self.backend.name == 'mac-app': return os.path.join(self.run, 'support', 'save')
        return None

    def saves_valid(self):
        root = self.save_root()
        if not root or not os.path.isdir(root): return True, f'not checked on the {self.backend.name} backend (no save directory)'
        sys.path.insert(0, os.path.join(DM, 'verify')); import d2save   # noqa: PLC0415  # pyright: ignore[reportMissingImports]
        res = d2save.check_dir(root); bad = [(f, p) for f, p in res if p]
        return not bad, (f'{bad[0][0]}: {"; ".join(bad[0][1])[:140]}' if bad else f"{len(res)} files, {sum(f.endswith('.d2s') for f, _ in res)} .d2s, all valid")

    def snapshot(self, why):   # 红时现场：问宿主要引擎快照（面板栈、焦点、存盘状态、最近的动作与界面消息），存成 engine.json | the state on red: ask the host for the engine snapshot (panel stack, focus, save state, latest actions and UI messages), stored as engine.json
        if self.snapped or not self.c or not self.backend.alive(): return
        self.snapped = True
        try: r = self.c.cmd('engine', reply_timeout=5)
        except (dmctl.CtlError, TimeoutError, OSError) as e: r = {'error': str(e)}
        # 再要一份线程现场（各客体线程在等什么 + 图形侧等待点，同看门狗那份）写进宿主日志：卡住的局在被收掉之前留下诊断（看门狗按 DM_WATCH 要等到场景超时之后才开口）
        # also ask for the thread state (what each guest thread waits on + the graphics wait points, the watchdog's dump) into the host log: a stuck run leaves a diagnosis before it is shut down (the watchdog, on DM_WATCH, would speak only after the scenario timeout)
        try: self.c.cmd('dump', reply_timeout=10)
        except (dmctl.CtlError, TimeoutError, OSError): pass
        with open(os.path.join(self.run, 'engine.json'), 'w', encoding='utf-8') as f:
            json.dump(dict(why=why, **{k: v for k, v in r.items() if k not in ('id', 'cmd', 'ok')}), f, ensure_ascii=False, indent=1)

    def log_scans(self):
        """跑完查日志：消毒器报告（总查，有就判红）与 Metal 校验层消息（开了 --metal-validation 才查；lint 只汇总）。汇总写进结果目录的 sanitizer.txt / metal_validation.txt。 | Log scans after the run: sanitizer reports (always; any is red) and Metal validation messages (only with --metal-validation; lint only summarizes). Summaries go to sanitizer.txt / metal_validation.txt in the result folder."""
        sys.path.insert(0, os.path.join(DM, 'verify')); import assertlib   # noqa: PLC0415  # pyright: ignore[reportMissingImports]
        lf = getattr(self.backend, 'log_file', None)
        logs = [x for x in ((lf() if lf else None), os.path.join(self.run, 'launch.log')) if x and os.path.exists(x)]   # mac-app 的 stderr 在 launch.log | the mac-app stderr is in launch.log
        out = []
        if 'saves_valid' not in [c['op'] for c in self.checks] and self.save_root() and os.path.isdir(self.save_root() or ''):   # 每局都核已提交的存档（场景自己写了 check saves_valid 就不重复） | every run checks its committed save (not repeated when the scenario has its own check saves_valid)
            ok, why = self.saves_valid()
            out.append(dict(check='saves valid', ok=ok, detail=why)); self.say(f"CHECK {'✓' if ok else '✗'} saves valid — {why}")
        san = [r for x in logs for r in assertlib.sanitizers(x)]
        if san:
            with open(os.path.join(self.run, 'sanitizer.txt'), 'w', encoding='utf-8') as f: f.writelines(f'{n}\t{k}\t{w}\n' for k, w, n in san)
            why = f'{sum(n for _, _, n in san)} reports, first: {san[0][0]}: {san[0][1][:140]}'
            out.append(dict(check='no sanitizer reports', ok=False, detail=why)); self.say(f'CHECK ✗ no sanitizer reports — {why}')
        if self.metal:
            mv = [r for x in logs for r in assertlib.metal_validation(x)]
            with open(os.path.join(self.run, 'metal_validation.txt'), 'w', encoding='utf-8') as f: f.writelines(f'{n}\t{t}\t{m}\n' for t, m, n in mv)
            ok = self.metal == 'lint' or not mv
            why = f'{sum(n for _, _, n in mv)} messages of {len(mv)} kinds' + (f', top: {mv[0][0]}: {mv[0][1][:120]}' if mv else '') + (' (lint: summary only)' if self.metal == 'lint' else '')
            out.append(dict(check=f'metal validation ({self.metal})', ok=ok, detail=why)); self.say(f"CHECK {'✓' if ok else '✗'} metal validation ({self.metal}) — {why}")
        return out

    def go(self):
        t0 = time.time(); fail: dict[str, Any] | None = None; name = self.meta['name']; unsupported = ''
        self.say(f'场景 | scenario {name}（{self.backend.name}，{len(self.steps)} 步 | steps）→ {self.run}')
        if self.meta['schemes'] and self.scheme not in self.meta['schemes']:
            line = f"SCENARIO {name} SKIP not written for the {self.scheme} scheme (its schemes: {','.join(self.meta['schemes'])})"
            self.say(line)
            return dict(name=name, verdict='SKIP', backend=self.backend.name, dir=self.run, line=line), 0
        if self.meta['requires'] and self.backend.name not in self.meta['requires']:
            line = f"SCENARIO {name} SKIP 只在 {','.join(self.meta['requires'])} 上跑 | only runs on {','.join(self.meta['requires'])}"
            self.say(line)
            return dict(name=name, verdict='SKIP', backend=self.backend.name, dir=self.run, line=line), 0   # line: a skipped front run prints it bare too (run_scenario)
        tsv = open(os.path.join(self.run, 'steps.tsv'), 'w', encoding='utf-8'); tsv.write('步 | step\t行 | line\t结果 | result\t秒 | s\t说明 | detail\n')
        try:
            if self.backend.name in ('cli', 'mac-app'):
                env = os.environ | scn_env(self.meta['env'], self.run)
                cwd = Path(DM) / 'host' if self.backend.name == 'cli' else Path.cwd()
                try:
                    workspace_storage.check_recording(env, cwd)
                except (ValueError, OSError) as exc:
                    raise ScenarioError(f"【红】 Recording preflight failed. {exc}") from exc
            self.c = self.backend.start()
            if self.on_started: self.on_started(self.backend)
            deadline = t0 + self.meta['timeout']
            for i, st in enumerate(self.steps, 1):
                if time.time() > deadline: fail = dict(step=i, line=st['line'], reason=f"scenario timeout {self.meta['timeout']} s"); break
                mark = self.cc.mark(); s = time.time(); self.marks.append(mark)
                if st.get('only') and self.scheme_name() not in st['only']:
                    self.say(f"STEP {i:>2} skip         {st['line']}  → only in {','.join(st['only'])}"); tsv.write(f"{i}\t{st['line']}\tskip\t0\tonly {','.join(st['only'])}\n"); continue
                try:
                    if self.thermal_guard:
                        try:
                            self.thermal_guard.check(Path(self.run) / 'port.log', st['op'] == 'mark')
                        except ValueError as e:
                            raise ScenarioError(str(e)) from e
                    r = self.do(st)
                    ok, detail = True, r
                except Unsupported as e: unsupported = f'step {i} ({st["line"]}): {e}'; self.say(f"STEP {i:>2} ⚪   {st['line']}  → {e}"); break
                except (ScenarioError, dmctl.CtlError, dmctl.BadEvent, TimeoutError, OSError) as e: ok, detail = False, str(e)
                dt = time.time() - s
                text = detail if isinstance(detail, str) else json.dumps(detail, ensure_ascii=False) if detail else ''
                tag = 'ok' if ok else 'try' if st.get('soft') else 'RED'
                self.say(f"STEP {i:>2} {tag:<3} {dt:6.2f}s  {st['line']}" + (f'  → {text[:160]}' if text else ''))
                tsv.write(f"{i}\t{st['line']}\t{tag}\t{dt:.3f}\t{text[:300]}\n")
                if ok and st['line'].split()[0] == 'mem':   # memory reads are kept whole (steps.tsv cuts details at 300 characters)
                    with open(os.path.join(self.run, 'mem.ndjson'), 'a', encoding='utf-8') as f: f.write(json.dumps(dict(step=i, line=st['line'], **(detail if isinstance(detail, dict) else {'text': text}))) + '\n')
                self.records.append(dict(step=i, line=st['line'], ok=ok, soft=bool(st.get('soft')), s=round(dt, 3), detail=text[:300]))
                self.prev_mark = mark
                red = next((e for e in self.cc.events if e.get('ev') in BAD), None)
                if red and not self.snapped: self.snapshot(f"first red event: {red.get('ev')} {red.get('code', '')}".strip())
                if not ok and not st.get('soft'): fail = dict(step=i, line=st['line'], reason=text); break
        except ScenarioError as e:
            fail = dict(step=0, line='start', reason=str(e))
        finally:
            tsv.close()
            if fail and fail.get('step'): self.snapshot(f"step {fail['step']} failed: {fail['line']}")
            if self.backend.alive() and self.c:
                try: self.c.cmd('quit', reply_timeout=5)
                except (dmctl.CtlError, TimeoutError, OSError): pass
                self.backend.wait_exit(10)
            if self.c: self.c.close()
            self.backend.stop()
        cj = os.path.join(self.run, 'crash.json')
        if os.path.exists(cj):   # 进程崩了：现场符号化进 crash.txt，系统的 .ips 也收进结果目录，判红原因直接说崩在哪 | the process crashed: the state is symbolicated into crash.txt, the system .ips is collected into the result folder, and the red reason says where it crashed
            import contextlib, io, crashlog   # noqa: E401, PLC0415
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                try: cr = crashlog.show(cj, None)
                except (OSError, ValueError, KeyError): cr = {}
                crashlog.collect('D2RMobile' if self.backend.name == 'mac-app' else 'dmhost', t0, self.run)
            with open(os.path.join(self.run, 'crash.txt'), 'w', encoding='utf-8') as f: f.write(buf.getvalue())
            top = next((fr for fr in cr.get('frames', []) if fr.get('name') or fr.get('where')), {})
            what = f"crash {cr.get('signal', '?')} at " + (' '.join(x for x in (top.get('where'), top.get('name')) if x) or '?')
            fail = dict(step=(fail or {}).get('step', len(self.steps)), line=(fail or {}).get('line', '(after the steps)'), reason=what + (f"; {fail['reason']}" if fail else ''))
        checks = (self.final_checks() if not fail or fail['step'] else []) + self.log_scans()
        det = disturbed(self.events(), self.marks, [st['op'] for st in self.steps], self.front, fs_times({**os.environ, **self.meta['env']})) if self.windowed and self.c else dict(disturbed=[], took_front=[], front_by_user=[])
        if det['took_front']:   # a background run that took the front by itself is a bug of the run's own (front_mac.m), red
            why = '; '.join(f"t={x['t']:.2f} step {x['step']}: {x['what']}" for x in det['took_front'])[:200]
            checks.append(dict(check='background run kept the background', ok=False, detail=why)); self.say(f'CHECK ✗ background run kept the background — {why}')
        for x in det['front_by_user']: self.say(f"  # note: the app came to the front at t={x['t']:.2f} (step {x['step']}), after launch and outside the run's own requests: the user's")
        bad_ck = [c for c in checks if not c['ok']]
        verdict = 'OK' if not fail and not bad_ck else 'RED'
        if unsupported and verdict == 'OK':   # the steps before it passed: the scenario is not judged for this scheme (⚪, exit 3), never RED
            line = f'⚪ SCENARIO {name} not judged for the {self.scheme_name()} scheme: {unsupported[:160]}'; self.say(line)
            res = dict(name=name, backend=self.backend.name, verdict='UNAVAILABLE', reason=f'not judged: {unsupported}', steps=self.records, checks=checks, dir=self.run, line=line,
                       bgrun=self.bgrun, disturbed=det['disturbed'] if self.front else [], front_by_user=det['front_by_user'])
            with open(os.path.join(self.run, 'result.json'), 'w', encoding='utf-8') as f: json.dump(res, f, ensure_ascii=False, indent=1)
            return res, 3
        why = f"step {fail['step']} ({fail['line']}): {fail['reason'][:160]}" if fail else f'check: {bad_ck[0]["check"]} — {bad_ck[0]["detail"][:120]}' if bad_ck else f'{len(self.steps)} steps, {len(checks)} checks'
        line = f'SCENARIO {name} {verdict} {why} 用时 {time.time() - t0:.0f} 秒'
        self.say(line)
        res = dict(name=name, backend=self.backend.name, verdict=verdict, reason=why, failed=fail, steps=self.records, checks=checks, dir=self.run, elapsed_s=round(time.time() - t0, 1),
                   bgrun=self.bgrun, disturbed=det['disturbed'] if self.front else [], front_by_user=det['front_by_user'], line=line)
        if self.graphics_inputs is not None:
            res['graphics_inputs'] = self.graphics_inputs
        with open(os.path.join(self.run, 'result.json'), 'w', encoding='utf-8') as f: json.dump(res, f, ensure_ascii=False, indent=1)
        return res, 0 if verdict == 'OK' else 1


def run_scenario(path, backend, out, headless, metal, redo, make=None, extra_env=None):
    """One scenario file. A front run that came out disturbed is redone in a new run folder (the disturbed one is kept), at most `redo` times, then
    reported "not judged" (⚪ line, verdict UNAVAILABLE, code 3). Only the judged front attempt's verdict line is printed bare. make(out) builds the Runner (tests);
    extra_env = run --env, merged into the scenario's env (the command line wins)."""
    mk = make or (lambda o: Runner(path, backend, o, headless, metal=metal, extra_env=extra_env))
    attempt = 0
    while True:
        r = mk(out if not attempt or out is None else f'{out}_redo{attempt}')
        res, code = r.go()
        if not res.get('disturbed'):
            if r.front: print(res['line'], flush=True)
            return dict(res, attempts=attempt + 1), code
        what = '; '.join(x['what'] for x in res['disturbed'])[:160]
        if attempt >= redo:
            print(f"⚪ SCENARIO {res['name']} not judged: disturbed ({what})", flush=True)
            return dict(res, verdict='UNAVAILABLE', reason=f'not judged: disturbed ({what})', attempts=attempt + 1), 3
        attempt += 1
        print(f"SCENARIO {res['name']} DISTURBED {what} (redo {attempt}/{redo})", flush=True)


def main(argv):
    ap = argparse.ArgumentParser(prog='scenario.py', description='Run scenario files through the control port (dm/verify/scenarios/README.md).')
    sub = ap.add_subparsers(dest='cmd', required=True)
    r = sub.add_parser('run'); r.add_argument('files', nargs='+'); r.add_argument('--backend', default='cli', choices=('cli', 'mac-app', 'ios-mac', 'device'))
    r.add_argument('--out'); r.add_argument('--headless', action='store_true')
    r.add_argument('--keep', action='store_true', help='pin default scenario output including screenshots and raw frames')
    r.add_argument('--metal-validation', choices=sorted(METAL_VALIDATION), help='turn on the Metal validation layers; messages go to metal_validation.txt (lint: summary only)')
    r.add_argument('--env', action='append', default=[], help='K=V words (repeatable, shell-quoted) merged into every scenario\'s env; the command line wins')
    r.add_argument('--front', action='store_true', help='run windowed scenarios in front (DM_TEST_BGRUN=0), to watch them; judged for disturbances and redone')
    r.add_argument('--redo', type=int, default=2, help='how many times a disturbed front run is redone before it is reported not judged (default 2)')
    r.add_argument('--scheme', choices=SCHEMES, help='the control scheme of the scheme-neutral steps (default: the first of a scenario\'s schemes header)')
    r.add_argument('--aspect', help='a fake main-screen shape for the run, e.g. 16x10 (DM_TEST_SCREEN_ASPECT)')
    c = sub.add_parser('check'); c.add_argument('files', nargs='+')
    a = ap.parse_args(argv)
    if a.cmd == 'check':
        bad = 0
        for f in a.files:
            try: meta, steps, checks = parse(f); print(f"SCENARIO-CHECK {meta['name']} OK {len(steps)} steps, {len(checks)} checks")
            except ScenarioError as e: bad += 1; print(f'SCENARIO-CHECK {os.path.basename(f)} RED {e}')
        return 1 if bad else 0
    extra = {}
    for it in a.env:
        for kv in shlex.split(it):
            if '=' not in kv or kv.startswith('='): print(f'🔴 --env takes K=V words (got {kv!r})'); return 2
            k, v = kv.split('=', 1); extra[k] = v
    if a.front: os.environ['DM_TEST_BGRUN'] = '0'
    if a.scheme: os.environ['SCN_SCHEME'] = a.scheme
    if a.aspect: os.environ['DM_TEST_SCREEN_ASPECT'] = a.aspect
    held = game_lock(__file__, argv, f"scenario {' '.join(os.path.basename(f) for f in a.files)[:60]} ~{len(a.files) * 2} min", a.backend == 'mac-app' or (a.backend == 'cli' and not a.headless))
    if held is not None: return held
    results: list[dict[str, Any]] = []; codes: list[int] = []
    if a.metal_validation in ('shader', 'all') and not a.headless:
        # Older Mac hosts can crash inside applyResidencySets during presentation.
        print('NOTE Windowed shader validation includes presentation. If it crashes in applyResidencySets, '
              'preserve the failed run and compare --headless separately.', flush=True)
    for f in a.files:
        try:
            ensure_save(parse(f)[0]['save'], a.headless)
            res, code = run_scenario(f, a.backend, a.out if len(a.files) == 1 else None, a.headless, a.metal_validation, a.redo, extra_env=extra)
        except ScenarioError as e: res, code = dict(name=os.path.basename(f), verdict='RED', reason=str(e)), 1; print(f'SCENARIO {os.path.basename(f)} RED {e}')
        results.append(res); codes.append(code)
    rc = final_rc(codes)
    if not a.out:
        for result in results:
            if result.get('dir') and (a.keep or (rc == 0 and result['verdict'] == 'OK')):
                workspace_storage.finish_run(DM_ROOT, result['dir'], keep=a.keep)
    print('RESULT ' + json.dumps(dict(name='scenario', verdict={0: 'OK', 3: 'UNAVAILABLE'}.get(rc, 'RED'), scenarios=[dict(name=r['name'], verdict=r['verdict'], reason=r.get('reason'), dir=r.get('dir')) for r in results]), ensure_ascii=False))
    return rc


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
