"""Synthetic feedback, allocator reuse and route evidence for the Mac scene checker."""

import unittest
from pathlib import Path

from scene_check import AREAS, analyze, check_slots, summarize


def submit(fence, slot, prev=0, done=0):
    return {'ev': 'gpu_submit', 'fence': fence, 'slot': slot, 'previous': prev,
            'completed': done, 'mask': 15, 'ray': 'rt_key'}


def feedback(fence):
    return {'ev': 'gpu_feedback', 'phase': 'done', 'fence': fence, 'code': 0}


class SceneEvidence(unittest.TestCase):
    def test_unordered_feedback(self):
        records = [(7, 'submit', 1), (3, 'submit', 3), (4, 'submit', 12), (4, 'done', 0),
                   (12, 'submit', 15), (12, 'error', 0), (7, 'error', 0), (1, 'submit', 0)]
        self.assertEqual(summarize(iter(records)), {
            'first_pending': 1, 'first_error': 7, 'counts': (0, 0, 1, 1)})
        self.assertEqual(summarize([])['counts'], (0, 0, 0, 0))

    def test_reject_bad_lifecycles(self):
        sent, done = (1, 'submit', 0), (1, 'done', 0)
        for rows in ([done], [sent, sent], [sent, done, sent], [sent, done, done],
                     [sent, (1, 'done', 1)], [(1, 'submit', True)], [(True, 'submit', 1)],
                     [(1, 'submit', 16)], [(0, 'submit', 1)], [(1, 'invalid', 0)]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                summarize(rows)

    def test_exact_previous_fence(self):
        events = [submit(1, 0), submit(2, 1), feedback(2)]
        reuse = submit(3, 0, 1, 2)
        with self.assertRaisesRegex(ValueError, 'unconfirmed reuse'):
            check_slots([*events, reuse])
        self.assertEqual(check_slots([*events, feedback(1), reuse]), 1)
        for bad in (submit(3, 0, 2, 2), submit(3, 0, 1, 0), submit(4, 0, 1, 2), submit(3, 0, 1, 3)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                check_slots([*events, feedback(1), bad])

    def setUp(self):
        path = Path(__file__).parent / 'scenarios/scene_change.scn'
        steps = [{'ok': True, 'soft': False, 'line': s} for s in path.read_text().splitlines()
                 if s.startswith(('expect_state ', 'goto '))]
        self.result = {'name': 'scene_change', 'verdict': 'OK', 'disturbed': [], 'bgrun': '0', 'backend': 'cli',
                       'steps': steps, 'checks': [{'check': 'metal validation (api)', 'ok': True}]}
        self.events: list[dict] = [{'ev': 'game_enter'}, {'ev': 'loading_done'}, {'ev': 'rt_init'}, {'ev': 'fg_shown'}]
        for i, name in enumerate(['town', *(f'visit_{i:02}_{a}' for i, a in enumerate(AREAS, 1)), 'end']):
            self.events.append({'ev': 'mark', 'name': name})
            if name != 'end':
                self.events.extend((submit(i + 1, 0, i, i), feedback(i + 1)))
        self.events.append({'ev': 'exit', 'code': 0})
        for seq, event in enumerate(self.events):
            event['seq'] = seq

    def test_route(self):
        self.assertEqual(analyze(self.result, self.events, 'full')['transitions'], 18)
        for mode in ('no_fg', 'no_rt'):
            with self.assertRaises(ValueError):
                analyze(self.result, self.events, mode)

    def test_incomplete_or_disturbed(self):
        for field, value in [('disturbed', ['focus']), ('steps', []), ('checks', []), ('verdict', 'RED')]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                analyze({**self.result, field: value}, self.events, 'full')
        for index, changes in [(4, {'name': 'wrong'}), (5, {'ray': ''}), (6, {'phase': 'error'}),
                               (6, {'code': 7}), (-2, {'ev': 'gpu_lost'}), (-1, {'code': 1}), (5, {'seq': 4})]:
            events = list(self.events)
            events[index] = {**events[index], **changes}
            with self.subTest(index=index), self.assertRaises(ValueError):
                analyze(self.result, events, 'full')


if __name__ == '__main__':
    unittest.main()
