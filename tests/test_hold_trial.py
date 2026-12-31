import json
from pathlib import Path
from unittest import TestCase

from tools.edge_trial import profile_stats
from tools.hold_trial import verify_timing


class TimerHold(TestCase):
    def test_first_fix_during_pause(self):
        text = ('FIX19,12000,2,1,1\nNAV25,1,null,0,-1,1,0\nHOLD35,1,PAUSED\n'
                'FR08,12020,1,20,5,10,0,2,100000,100000,158496,258496,0,1\n')
        self.assertEqual(profile_stats(text, 1)['paused_fixes'], [1])
        for bad in (text.replace('HOLD35', 'OTHER'), text.replace('HOLD35,1', 'HOLD35,2'),
                    text+'RET31,1,OFF ROUTE,-,-\n', text.replace('null,0,-1', 'null,0,7'),
                    text+'HOLD35,1,PAUSED\n'):
            with self.assertRaises(ValueError):
                profile_stats(bad, 1)

    def test_timing_gate(self):
        raw = dict(start=0, play=250, pause1=15000, resume1=36000, lap=65000,
                   pause2=92000, resume2=103000, stop=122500, save=122850)
        rows = [dict(kind=k, at_s=t) for k, t in [('pause',15), ('resume',36), ('manual',65),
                                                    ('pause',92), ('resume',103), ('stop',123)]]
        fit = dict(timeline=dict(actions=rows, issues=[]), timer_s=90.5, elapsed_s=122.5,
                   lap_check=dict(observed=2, ordered=True, count_ok=True, timer_s_ok=True,
                                  distance_m_ok=True))
        self.assertEqual(verify_timing(raw, fit)[1], [])
        rows.pop(2)
        fit['timer_s'] = 92.501
        fit['lap_check']['count_ok'] = False
        self.assertEqual(len(verify_timing(raw, fit)[1]), 3)

    def test_release_pair(self):
        folder = Path('docs/measurements/hold')
        data = json.loads((folder/'results.json').read_text())
        meta = json.loads((folder/'build.json').read_text())
        self.assertEqual(data['input_sha256'], meta['trial_sha256'])
        self.assertNotEqual(meta['old_field_sha256'], meta['programs']['field.prg']['sha256'])
        old, new = (data['trials'][key] for key in ('old', 'new'))
        self.assertNotEqual(old['decoded']['sha256'], new['decoded']['sha256'])
        for trial, gaps in ((old, [6, 6, 6]), (new, [7, 6, 6])):
            self.assertEqual(trial['decoded']['issues'], [])
            self.assertEqual(len(trial['operations']['matched']), 6)
            self.assertEqual(trial['operations']['missing'], [])
            self.assertEqual(trial['operations']['extra'], [])
            self.assertEqual(trial['matched'], trial['timer_gps'])
            self.assertEqual(trial['issues'], ['净计时与计划相差超过 2 秒'])
            self.assertEqual([g['timer_s'] for g in trial['gaps']], gaps)
