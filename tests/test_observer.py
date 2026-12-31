import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from tools.observer_check import compare
from tools.outdoor import compare_actions, read_observations


def actions(*items):
    return [dict(kind=k,at_s=t) for k,t in items]


class Observation(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)/'field01.fit'
        self.csv = self.path.with_suffix('.events.csv')
        self.backup = self.path.with_suffix('.observer.json')
        self.csv.write_text('kind,at_s\nmanual,8.125\npause,10\nresume,20\nstop,30\n')
        self.log = dict(version=1,run_id='field01',state='saved',warnings=[],undo=[],
                        events=[dict(kind=k,ms=v) for k,v in [('start',0),('manual',8125),
                                ('pause',10000),('resume',20000),('stop',30000),('save',32123)]])

    def write(self):
        self.backup.write_text(json.dumps(self.log))

    def test_optional_backup(self):
        rows,info = read_observations(self.path)
        self.assertEqual(len(rows),4)
        self.assertEqual(info,dict(issues=[]))
        self.write()
        self.assertEqual(read_observations(self.path)[1],
                         dict(issues=[],stop_to_save_s=2.123,undo_count=0,warning_count=0))

    def test_wrong_file_or_out_of_order(self):
        for key,value in [('version',2),('run_id','stock01'),('events',list(reversed(self.log['events']))),
                          ('events',[dict(kind='start',ms=0),dict(kind='manual',ms=2.5)])]:
            with self.subTest(key=key):
                self.backup.write_text(json.dumps({**self.log,key:value}))
                with self.assertRaises(ValueError):
                    read_observations(self.path)

    def test_mismatch_cannot_silently_replace_csv(self):
        self.log['events'][1]['ms'] += 1
        self.log['warnings'] = ['sensitive note']
        self.log['undo'] = [dict(at_ms=4000)]
        self.write()
        rows,info = read_observations(self.path)
        self.assertEqual(rows[0]['at_s'],'8.125')
        self.assertEqual(len(info['issues']),2)
        self.assertEqual(info['undo_count'],1)
        self.assertNotIn('sensitive',str(info))

    def test_review_not_used_as_events(self):
        self.csv.rename(self.path.with_suffix('.review.csv'))
        self.write()
        rows,info = read_observations(self.path)
        self.assertIsNone(rows)
        self.assertEqual(len(info['issues']),2)

    def test_incomplete_save(self):
        self.log['events'].pop()
        self.log['state'] = 'stopped'
        self.write()
        info = read_observations(self.path)[1]
        self.assertNotIn('stop_to_save_s',info)
        self.assertIn('保存',info['issues'][0])

    def test_order_conflict_despite_matching_counts(self):
        observed = actions(('manual',9),('pause',10),('resume',20),('stop',30))
        actual = actions(('pause',9),('manual',10),('resume',20),('stop',30))
        found = compare_actions(observed,actual)
        self.assertFalse(found['missing'] or found['extra'])
        self.assertEqual([r['kind'] for r in found['order_conflicts'][0]],['manual','pause'])
        actual[0]['at_s']=10
        self.assertNotIn('order_conflicts',compare_actions(observed,actual))
        observed[0]['at_s']=10
        actual[0]['at_s']=9
        self.assertNotIn('order_conflicts',compare_actions(observed,actual))

    @patch('tools.observer_check.inspect')
    @patch('tools.observer_check.timer_audit')
    def test_invalid_sequence_blocks_duration(self,raw,inspect):
        raw.return_value = dict(issues=['连续停止'])
        report = compare(self.path)
        self.assertIn('连续停止',report['issues'])
        self.assertNotIn('clock_check',report)
        inspect.assert_not_called()

    @patch('tools.observer_check.inspect')
    @patch('tools.observer_check.timer_audit')
    def test_missing_pair_even_with_consistent_duration(self,raw,inspect):
        raw.return_value = dict(issues=[])
        inspect.return_value = dict(timeline=dict(issues=[],actions=actions(('manual',8),('stop',30))),
                                    duration_sources=dict(issues=[]),timer_s=20,elapsed_s=30)
        report = compare(self.path)
        self.assertFalse(report['clock_check']['outside_tolerance'])
        self.assertEqual([r['kind'] for r in report['action_check']['missing']],['pause','resume'])
        self.assertTrue(report['issues'])

    def test_archived_browser_exports(self):
        results = json.loads(Path('docs/measurements/observer/results.json').read_text())
        for name in ('two-map','two-control','steady-map','stress-map','burst-map'):
            data = results[name]
            self.assertFalse(data['observer']['issues'])
            log = data['commands']
            self.assertEqual(data['observer']['stop_to_save_s'],(log['save']-log['stop'])/1000)
        self.assertFalse(results['steady-map']['issues'] or results['two-map']['issues'])
        self.assertEqual(results['two-control']['matched'],6)
        self.assertEqual(results['two-control']['summary_minus_observed']['timer_s'],2.719)
        self.assertTrue(results['two-control']['issues'])
        self.assertEqual([s['kind'] for s in results['stress-map']['missing']],['pause','resume'])
        self.assertEqual(results['stress-map']['extra'],27)
        self.assertIsNone(results['burst-map']['summary_minus_observed'])
