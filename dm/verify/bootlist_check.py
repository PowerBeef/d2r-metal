#!/usr/bin/env python3
"""Check a learned boot list and compare pre-decoded animations with the game decoder.

Run enter_game headless with the same temporary list three times. Learn it, verify
the cache against ordinary decoding, then actually serve cached results. Stop on
the first error. --keep preserves the list alongside the separate scenario logs.
"""
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent


def parse_launch(code, stdout):
    """Only the scenario runner's final RESULT describes the requested launch."""
    record = next((line[7:] for line in reversed(stdout.splitlines()) if line.startswith('RESULT ')), '')
    try:
        data = json.loads(record)
    except ValueError:
        raise ValueError(f'no valid scenario result (exit {code})') from None
    rows = data.get('scenarios') if isinstance(data, dict) and data.get('name') == 'scenario' else None
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
        raise ValueError('expected one scenario result')
    row = rows[0]
    folder = row.get('dir')
    if code or data.get('verdict') != 'OK' or row.get('verdict') != 'OK' or row.get('disturbed', []) != []:
        raise ValueError(f"{row.get('reason') or 'scenario failed'} (exit {code}, {folder or '?'})")
    if row.get('name') != 'enter_game' or not isinstance(folder, str) or not os.path.isabs(folder):
        raise ValueError('expected an enter_game run directory')
    return Path(folder)


def launch(path, verify):
    args = [f'DM_BOOT_LIST={path}', 'DM_BOOT_LEARN=1']
    if verify:
        args.append('DM_GRANNY_VERIFY=1')
    result = subprocess.run([sys.executable, REPO / 'dm/tools/scenario.py', 'run', HERE / 'scenarios/enter_game.scn',
                             '--backend', 'cli', '--headless', '--env', shlex.join(args)],
                            stdout=subprocess.PIPE, text=True, cwd=REPO, check=False)
    folder = parse_launch(result.returncode, result.stdout)
    events = []
    with (folder / 'events.ndjson').open(errors='replace') as stream:
        for line in stream:
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if isinstance(event, dict):
                events.append(event)
    return folder, (folder / 'host.log').read_text(errors='replace'), events


def learned(path, events):
    for _ in range(50):  # Background writer may still be finishing after the menu.
        if path.exists():
            break
        time.sleep(0.1)
    with path.open() as stream:
        rows = sum(1 for line in stream if line.strip() and not line.startswith('#'))
    writes = [e for e in events if e.get('ev') == 'bootlist_written']
    if len(writes) != 1 or writes[0].get('ok') != 1:
        raise ValueError('expected one successful learned list write')
    placed, blocks = writes[0].get('placed'), writes[0].get('blocks')
    # bl_write publishes one line per placed block by atomic rename before emitting its event.
    if type(placed) is not int or type(blocks) is not int or not 0 < placed <= blocks:
        raise ValueError('invalid learned list counts')
    if rows != placed or placed < 0.9 * blocks:
        raise ValueError('incomplete learned list or too few blocks placed')
    return rows


def list_snapshot(path):
    """Catch silent replacements and in-place edits even when the row count is unchanged."""
    with path.open('rb') as stream:
        info = os.fstat(stream.fileno())
        return info.st_ino, info.st_mtime_ns, stream.read()


def check_cache(rows, log, events, verify):
    if any(e.get('ev') == 'bootlist_written' for e in events):
        raise ValueError('unexpected learned list write')
    boot = next((e for e in events if e.get('ev') == 'bootlist'), {})
    if 'the list this machine learned' not in log or boot.get('in_use') != 1 or boot.get('write'):
        raise ValueError('learned list missing, unused or rewritten')
    blocks = re.search(r'DM_TACT_PREFETCH：命中 (\d+)', log)
    if not blocks or int(blocks[1]) < 0.9 * rows:
        raise ValueError(f'fewer than 90% of {rows} listed blocks served')
    animations = re.search(r'Granny 预解码（到选角）：候选 \d+ 段、后台解完 \d+、失败 (\d+)；命中 (\d+)', log)
    if not animations or int(animations[1]):
        raise ValueError('missing animation summary or pre-decode failures')
    if verify:
        comparisons = re.findall(r'DM_GRANNY_VERIFY：逐段比对 一致 (\d+)、不一致 (\d+)', log)
        if len(comparisons) != 1 or not int(comparisons[0][0]) or int(comparisons[0][1]):
            raise ValueError(f'expected nonzero comparisons and no mismatches, got {comparisons}')
        return f'{comparisons[0][0]} animation segments matched ordinary decoding'
    if not int(animations[2]):
        raise ValueError('no animation cache hits')
    return f'{blocks[1]} of {rows} blocks served, {animations[2]} animation cache hits'


def main():
    tmp = Path(tempfile.mkdtemp(prefix='bootlist_check.'))
    path = tmp / 'bootlist_user.tsv'
    folders = set()
    try:
        rows = 0
        original = None
        for number, mode in enumerate(('learn', 'compare', 'serve'), 1):
            folder, log, events = launch(path, mode == 'compare')
            print(f'launch {number} {mode} ({folder})', flush=True)
            if folder in folders:
                raise ValueError('reused scenario directory')
            folders.add(folder)
            if mode == 'learn':
                rows = learned(path, events)
                original = list_snapshot(path)
                print(f'{rows} blocks learned')
            else:
                if list_snapshot(path) != original:
                    raise ValueError('learned list changed during warm startup')
                print(check_cache(rows, log, events, mode == 'compare'))
    except (OSError, ValueError) as error:
        print(f'BOOTLIST RED launch {number} {mode}: {error}')
        return 1
    finally:
        if '--keep' in sys.argv[1:]:
            print(f'List folder {tmp}')
        else:
            shutil.rmtree(tmp, ignore_errors=True)
    print('BOOTLIST OK')
    return 0


if __name__ == '__main__':
    sys.exit(main())
