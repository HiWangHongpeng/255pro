"""检查北京模拟器对照的输入、程序身份与结果一致性。"""
import json
from pathlib import Path
from unittest import TestCase

from tools.beijing_pair import sample_id, MODES, SLOTS
from tools.beijing_trial import SECONDS, seam_point


class BeijingPair(TestCase):
    def test_unique_coordinates(self):
        for i in (0,12,47,48,95,96,100):
            self.assertEqual(sample_id(seam_point(i)[::-1]),i)
        self.assertIsNone(sample_id(None))
        with self.assertRaises(ValueError):
            sample_id((40,115))

    def test_pair(self):
        root=Path('docs/measurements/beijing')
        hd=json.loads((root/'hd/trial.json').read_text())
        runs=[]
        for mode in MODES:
            path=root/'paired'/mode
            r=json.loads((path/'report.json').read_text())
            self.assertEqual(r['programs']['map'],hd['prg'])
            self.assertNotEqual(r['programs']['control'],hd['prg'])
            self.assertLessEqual(r['play_skew_ms'],500)
            for name in SLOTS:
                s=r[name]
                self.assertTrue(s['decoded']['timing_agrees'] and s['crc'])
                self.assertEqual(s['decoded']['pauses'],1)
                self.assertEqual(len(s['decoded']['actions']['manual']),int(mode=='lap'))
                self.assertEqual('lap' in s['actions_ms'],mode=='lap')
                self.assertEqual(len(s['fixes']),s['timer_gps'])
                self.assertEqual(s['memory']['samples'],SECONDS*4)
                self.assertEqual(s['memory']['unknown'],0)
                self.assertEqual(s['summary_input'],s['lap_inputs'][0])
                self.assertEqual(s['finish']['lap_to_session_m']>30,mode=='lap')
            a,b=({i for t,i in r[slot]['fixes']} for slot in SLOTS)
            self.assertEqual(r['input_seconds'],dict(shared=sorted(a&b),
                only_map=sorted(b-a),only_control=sorted(a-b)))
            frames=json.loads((path/'frames.json').read_text())
            screen=r['map']['screen']
            self.assertEqual(len(frames),screen['checked'])
            self.assertEqual(len(frames),screen['confirmed'])
            self.assertTrue(all(x[3]>=.90 for x in frames))
            self.assertFalse(screen['missing_red'])
            self.assertFalse(screen['backwards'])
            self.assertTrue(screen['crosses'])
            runs.append(r)
        for k in ('gpx','programs'):
            self.assertEqual(runs[0][k],runs[1][k])
        self.assertEqual(len({r[s]['decoded']['sha256'] for r in runs for s in SLOTS}),4)
