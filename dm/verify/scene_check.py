"""Check a private scene-change run against Metal feedback and the 18 required visits."""

import argparse
import json
from itertools import pairwise
from pathlib import Path

AREAS = (83, 79, 83, 75, 83, 1) * 2 + (2, 8, 2, 8, 2, 1)
RAYS = ('rt_key', 'rt_ao', 'rt_char', 'rt_local', 'rt_refl')


def summarize(records):
    """Count work on successful main submissions. Missing feedback alone cannot prove a hang."""
    pending = {}
    finished = set()
    first_error = None
    counts = [0] * 4
    for row in records:
        if not isinstance(row, tuple) or len(row) != 3:
            raise ValueError('expected (fence, phase, mask)')
        fence, phase, mask = row
        if type(fence) is not int or fence <= 0 or type(mask) is not int or not 0 <= mask <= 15:
            raise ValueError('invalid fence or stage mask')
        if phase == 'submit':
            if fence in pending or fence in finished:
                raise ValueError(f'duplicate submission {fence}')
            pending[fence] = mask
        elif phase in ('done', 'error') and not mask and fence in pending:
            submitted = pending.pop(fence)
            finished.add(fence)
            if phase == 'done':
                for bit in range(4):
                    counts[bit] += (submitted >> bit) & 1
            elif first_error is None or fence < first_error:
                first_error = fence
        else:
            raise ValueError(f'invalid feedback for fence {fence}')
    return {'first_pending': min(pending, default=None), 'first_error': first_error, 'counts': tuple(counts)}


def gpu_records(events):
    for event in events:
        if event['ev'] == 'gpu_submit':
            yield event['fence'], 'submit', event['mask']
        elif event['ev'] == 'gpu_feedback':
            phase = event['phase']
            if phase not in ('done', 'error') or type(event['code']) is not int or (phase == 'done' and event['code']):
                raise ValueError('invalid GPU feedback status')
            yield event['fence'], phase, 0


def check_slots(events):
    """A later completion cannot establish success for a different allocator."""
    last, state = {}, {}
    next_fence, reuses, watermark = 1, 0, 0
    for event in events:
        if event['ev'] == 'gpu_submit':
            fence, slot = event['fence'], event['slot']
            prev, completed = event['previous'], event['completed']
            if any(type(i) is not int or i < 0 for i in (fence, slot, prev, completed)):
                raise ValueError(f'invalid allocator data at fence {fence}')
            if fence != next_fence or prev != last.get(slot, 0) or not max(prev, watermark) <= completed < fence:
                raise ValueError(f'invalid slot state at fence {fence}')
            if prev:
                if state.pop(prev, None) != 'done':
                    raise ValueError(f'unconfirmed reuse of {prev} at fence {fence}')
                reuses += 1
            last[slot], state[fence], watermark = fence, 'pending', completed
            next_fence += 1
        elif event['ev'] == 'gpu_feedback':
            fence = event['fence']
            if state.get(fence) != 'pending' or event['phase'] not in ('done', 'error'):
                raise ValueError(f'unexpected feedback for fence {fence}')
            state[fence] = event['phase']
    return reuses


def check_route(result, events, mode):
    if (result['name'] != 'scene_change' or result['verdict'] != 'OK' or result['disturbed']
            or result['bgrun'] != '0' or result['backend'] != 'cli'):
        raise ValueError('need a successful, undisturbed foreground CLI run')
    checks = result['checks']
    if not all(c['ok'] for c in checks) or not any(
            c['check'] in ('metal validation (api)', 'metal validation (all)') for c in checks):
        raise ValueError('missing Metal validation or failed scenario check')
    steps = [s['line'] for s in result['steps'] if s['ok'] and not s['soft']]
    visits = [int(s.split()[1]) for s in steps if s.startswith('goto ')]
    states = [s for s in steps if s.startswith('expect_state area=')]
    if visits != list(AREAS) or states != [
        f'expect_state area={area} in_game=true hp>=1 ev_dropped=0' for area in (*AREAS, 1)
    ]:
        raise ValueError('the route or its character checks are incomplete')

    kinds = [e['ev'] for e in events]
    for i, event in enumerate(events):
        if event['seq'] != i or event['ev'] in ('gpu_lost', 'crash', 'fatal', 'game_leave', 'red') or (
                event.get('name') == 'FatalErrorPanel'):
            raise ValueError(f'failed session or missing evidence at event {i}')
    milestones = [k for k in kinds if k in ('game_enter', 'loading_done', 'mark', 'exit')]
    marks = [e['name'] for e in events if e['ev'] == 'mark']
    expected = ['town', *(f'visit_{i:02}_{a}' for i, a in enumerate(AREAS, 1)), 'end']
    if (marks != expected or milestones != ['game_enter', 'loading_done', *(['mark'] * len(expected)), 'exit']
            or events[-1]['ev'] != 'exit' or events[-1]['code'] != 0):
        raise ValueError('incomplete session, route markers or shutdown')
    if ('fg_shown' in kinds) != (mode != 'no_fg') or ('rt_init' in kinds) != (mode != 'no_rt'):
        raise ValueError('observed renderer events do not match requested mode')
    indices = [i for i, kind in enumerate(kinds) if kind == 'mark']
    for start, stop in pairwise(indices):
        masks = [e['mask'] for e in events[start:stop] if e['ev'] == 'gpu_submit']
        if not masks or (mode != 'no_rt' and not any(mask & 8 for mask in masks)):
            raise ValueError(f"missing render work after {events[start]['name']}")


def analyze(result, events, mode):
    report = summarize(gpu_records(events))
    if report['first_pending'] is not None or report['first_error'] is not None:
        raise ValueError(f'incomplete or failed GPU feedback {report}')
    report['reuses'] = check_slots(events)
    check_route(result, events, mode)
    submits = [e for e in events if e['ev'] == 'gpu_submit']
    if not submits or not report['reuses']:
        raise ValueError('missing allocator history')
    if any((e['ray'] not in RAYS if e['mask'] & 8 else e['ray'] != '') for e in submits):
        raise ValueError('inconsistent first ray dispatch')
    counts = report['counts']
    if (mode == 'no_rt' and any(counts)) or (mode != 'no_rt' and not all(counts)):
        raise ValueError(f'unexpected ray work {counts}')
    report.update(mode=mode, submissions=len(submits), transitions=len(AREAS))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    parser.add_argument('mode', choices=('full', 'no_rt', 'no_fg'))
    args = parser.parse_args()
    try:
        result = json.loads((args.run / 'result.json').read_text())
        with (args.run / 'events.ndjson').open() as stream:
            events = [json.loads(line) for line in stream]
        print(json.dumps(analyze(result, events, args.mode)))
    except (OSError, KeyError, ValueError, TypeError, IndexError) as exc:
        parser.exit(1, f'【红】scene evidence rejected ({exc})\n')


if __name__ == '__main__':
    main()
