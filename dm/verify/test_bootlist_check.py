"""Exercise startup verdict parsing and animation cache checks without a game."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import bootlist_check as boot


def result(verdict='OK', **overrides):
    row = {'name': 'enter_game', 'verdict': 'OK', 'dir': '/tmp/run one'}
    row.update(overrides)
    return 'RESULT ' + json.dumps({'name': 'scenario', 'verdict': verdict, 'scenarios': [row]})


class StartupTests(unittest.TestCase):
    def test_only_final_result_counts(self):
        ok = result()
        self.assertEqual(boot.parse_launch(0, result('RED') + '\n' + ok + '\nnoise'), Path('/tmp/run one'))
        for line in ('RESULT {', 'RESULT []', result('RED'), result('UNAVAILABLE'),
                     result(name='other'), result(dir='relative'), result(disturbed=['sleep'])):
            with self.subTest(line=line), self.assertRaises(ValueError):
                boot.parse_launch(0, ok + '\n' + line)
        with self.assertRaisesRegex(ValueError, 'exit 1'):
            boot.parse_launch(1, ok)

    def test_crash_stops_before_cache_checks(self):
        out = io.StringIO()
        first = (Path('/tmp/first'), '', [])
        with patch.object(boot, 'launch', side_effect=[first, ValueError('SIGSEGV')]) as run, \
                patch.object(boot, 'learned', return_value=100), patch.object(boot, 'list_snapshot'), \
                contextlib.redirect_stdout(out):
            self.assertEqual(boot.main(), 1)
        self.assertEqual(run.call_count, 2)
        self.assertIn('BOOTLIST RED launch 2 compare: SIGSEGV', out.getvalue())
        self.assertNotIn('cache hits', out.getvalue())

    def test_published_list_matches_one_success_event(self):
        good = {'ev': 'bootlist_written', 'ok': 1, 'placed': 9, 'blocks': 10}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'list'
            path.write_text('# test\n' + 'row\n' * 9)
            self.assertEqual(boot.learned(path, [good]), 9)
            for events in ([], [good, good], [dict(good, placed=10)], [dict(good, placed=0)],
                           [dict(good, blocks=8)], [dict(good, blocks=11)], [dict(good, blocks=None)]):
                with self.subTest(events=events), self.assertRaises(ValueError):
                    boot.learned(path, events)

    def test_warm_launch_cannot_replace_or_edit_the_list(self):
        def launch(path, verify):
            if verify:
                path.write_text('new\n')
                return Path('compare'), '', []
            path.write_text('old\n')
            return Path('learn'), '', [{'ev': 'bootlist_written', 'ok': 1, 'placed': 1, 'blocks': 1}]

        out = io.StringIO()
        with patch.object(boot, 'launch', side_effect=launch), contextlib.redirect_stdout(out):
            self.assertEqual(boot.main(), 1)
        self.assertIn('learned list changed', out.getvalue())

    def test_cache_and_comparison_are_distinct(self):
        events = [{'ev': 'bootlist', 'in_use': 1, 'write': 0}]
        log = ('the list this machine learned\nDM_TACT_PREFETCH：命中 90\n'
               'Granny 预解码（到选角）：候选 3 段、后台解完 3、失败 0；命中 0\n')
        good = 'DM_GRANNY_VERIFY：逐段比对 一致 3、不一致 0\n'
        self.assertIn('3 animation segments', boot.check_cache(100, log + good, events, True))
        served = log.replace('命中 0', '命中 2')
        self.assertIn('2 animation cache hits', boot.check_cache(100, served, events, False))
        for summary in ('', good * 2, good.replace('一致 3', '一致 0'), good.replace('不一致 0', '不一致 1')):
            with self.subTest(summary=summary), self.assertRaises(ValueError):
                boot.check_cache(100, log + summary, events, True)
        for bad in (log + good, served.replace('90', '89'), served.replace('失败 0', '失败 1')):
            with self.assertRaises(ValueError):
                boot.check_cache(100, bad, events, False)
        with self.assertRaises(ValueError):
            boot.check_cache(100, served, [dict(events[0], write=1)], False)


if __name__ == '__main__':
    unittest.main()
