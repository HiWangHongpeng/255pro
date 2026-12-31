import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import numpy as np

from tools.step_trial import CASES, INPUTS, KEYS, SCHEDULE, commands, compare, offsets, review


def expected():
    raw = dict(start=12,play=260,pause1=24012,resume1=32012,
               pause2=44012,resume2=52012,stop=61012,save=61500)
    return commands(raw,names=KEYS,schedule=SCHEDULE)


def fit(*items, timer=45):
    return dict(elapsed_s=61,timer_s=timer,
                timeline=dict(actions=[dict(kind=k,at_s=t) for k,t in (*items,('stop',61))]))


class StepTrial(TestCase):
    def test_factorial_changes_only_designated_indices(self):
        steady = offsets('steady')
        self.assertEqual(steady.tolist(),list(range(0,211,3)))
        self.assertEqual(np.flatnonzero(offsets('prior')!=steady).tolist(),[1,3,5,7])
        self.assertEqual(np.flatnonzero(offsets('burst')!=steady).tolist(),[22,24,26,28,30,32])
        self.assertEqual((offsets('prior')+offsets('burst')-steady).tolist(),offsets('both').tolist())
        for case in CASES:
            self.assertEqual(offsets(case)[33:].tolist(),steady[33:].tolist())

    def test_missing_first_does_not_shift_second(self):
        sample = fit(('distance',4),('distance',8),('pause',45),('resume',52),timer=54)
        row = compare(expected(),sample)
        self.assertEqual([p['within_tolerance'] for p in row['pauses']],[False,True])
        self.assertEqual(row['pauses'][1]['overlap_s'],[(45,52)])
        self.assertEqual(row['pauses'][0]['auto_before'],2)
        self.assertEqual(row['operations']['extra'],[])
        self.assertEqual(len(row['operations']['missing']),2)
        self.assertEqual(row['clock']['summary_minus_observed']['timer_s'],9)
        self.assertNotIn('pause_deltas_s',row['clock'])

    def test_extra_lap_and_late_pause(self):
        sample = fit(('manual',20),('distance',25),('pause',27),('resume',32),
                     ('pause',45),('resume',53))
        row = compare(expected(),sample)
        self.assertEqual(row['pauses'][0]['auto_during'],1)
        self.assertEqual([p['within_tolerance'] for p in row['pauses']],[False,True])
        self.assertEqual([e['kind'] for e in row['operations']['extra']],['pause','manual'])

    def test_two_intervals_inside_one_request(self):
        sample = fit(('pause',24),('resume',26),('pause',27),('resume',32))
        row = compare(expected(),sample)
        self.assertEqual(len(row['pauses'][0]['overlap_s']),2)
        self.assertFalse(any(p['within_tolerance'] for p in row['pauses']))

    def test_wrong_program_and_track(self):
        with TemporaryDirectory() as folder:
            p = Path(folder)
            target = p/'programs.json'
            target.write_text(json.dumps(dict(map='0'*64,control='0'*64)))
            with self.assertRaisesRegex(ValueError,'程序'):
                review(p)
            target.write_text(json.dumps(dict(map='0'*64,control='1'*64)))
            (p/'burst.gpx').write_bytes(b'x')
            with self.assertRaisesRegex(ValueError,'输入'):
                review(p)

    def test_archived_event_sequences(self):
        root = Path('docs/measurements')
        result = json.loads((root/'step/results.json').read_text())
        previous = json.loads((root/'screen/programs.json').read_text())
        self.assertEqual(result['programs'],dict(map=previous['ordinary'],control=previous['timer']))
        self.assertEqual(result['inputs'],INPUTS)
        seen = set()
        for case in CASES:
            for field in ('map','control'):
                row = result['trials'][case][field]
                audit = row['timer_audit']
                self.assertTrue(audit['timing_agrees'])
                seen.add(audit['sha256'])
                count = sum(lap['trigger']==2 for lap in audit['laps'])
                self.assertEqual(count,2 if case in ('prior','both') else 0)
                if case in ('burst','both'):
                    self.assertFalse(row['strict'])
                    self.assertNotIn('clock',row)
                    self.assertEqual([e['event_type'] for e in audit['events']],[0,4,0,4,4])
                    self.assertEqual([e['at_s'] for e in audit['events']],
                                     [0,36 if field=='map' else 35,44,53,61])
                    self.assertTrue(audit['issues'])
                    self.assertEqual(row['alignment']['unmatched_event_indices'],[1,2,3])
                else:
                    self.assertTrue(row['strict'])
                    self.assertFalse(audit['issues'])
                    self.assertEqual(audit['sha256'],row['decoded']['sha256'])
        self.assertEqual(len(seen),8)
