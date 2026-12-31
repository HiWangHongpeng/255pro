import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image

from tools.ahead_trial import read_schedule
from tools.drift_trial import marker
from tools.far_branch_trial import SECONDS, SHOTS, TAGS, checks, classify_shift, interval, trajectory, transition
from tools.nav_trials import geometry
from tools.pulse_trial import templates
from tools.return_guard_trial import question, state


class FarBranchTrial(TestCase):
    def test_inputs(self):
        line = np.array([[0.,0.],[.45,0.],[1.,0.]])
        with patch('tools.far_branch_trial.reference',return_value=(line,geometry(line),np.array([0,50094,111320]))):
            pts = ET.fromstring(trajectory(None)).findall('.//{*}trkpt')
        self.assertEqual(len(pts),SECONDS+8)
        for i,x,y in ((0,351,0),(12,375,0),(53,375,51),(75,375,60),(76,51260,0),
                      (81,51270,0),(145,51262,0),(146,377,0),(170,425,0)):
            self.assertAlmostEqual(float(pts[i].get('lon'))*111320,x,places=3)
            self.assertAlmostEqual(float(pts[i].get('lat'))*111320,-y,places=3)

    def test_actual_times(self):
        screen = dict(frame_ms=[79999,80000,145999,146000],states=['off','hold','hold','back'])
        self.assertEqual(interval(screen,'states',80,146),['hold','hold'])
        screen['states'].pop()
        with self.assertRaises(ValueError):
            interval(screen,'states',80,146)

    def test_timing_cutoff(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/'far-new.ui'
            for delta in (1000,1001):
                path.write_text(f'play 0\nsample 125\nsample 375\nsample 625\nsample {875+delta}\n')
                if delta==1000:
                    self.assertEqual(read_schedule(path,'field',plan={'play':0},seconds=1)[2][-1],1875)
                else:
                    with self.assertRaisesRegex(ValueError,'far-new.ui.*1001 毫秒.*编号 3'):
                        read_schedule(path,'field',plan={'play':0},seconds=1)

    def test_switch_time(self):
        before = np.array([[0,15]])
        after = np.array([[-6,-22],[-5,-21]])
        for shift,quality,label in ((None,1,'unknown'),([0,15],1,'before'),([-6,-20],.7,'after'),
                                    ([-5,-21],.59,'unknown'),([0,0],1,'unknown')):
            row = dict(shift_px=shift,fraction=quality)
            self.assertEqual(classify_shift(row,before,after),label)
        rows = [dict(ms=75125+i*250,region='before' if i<9 else 'after') for i in range(13)]
        self.assertEqual(transition(rows,76),dict(last_old_ms=77125,first_new_ms=77375,elapsed_ms=1375))
        self.assertIsNone(transition(rows[:-1],76))
        self.assertIsNone(transition(rows,78))
        for i,key in ((8,'unknown'),(3,'after'),(11,'before')):
            original,rows[i]['region'] = rows[i]['region'],key
            self.assertIsNone(transition(rows,76))
            rows[i]['region'] = original

    def test_quarter_second_fault(self):
        n = 4*SECONDS
        screen = dict(frame_ms=list(range(125,SECONDS*1000,250)),states=['other']*n,
                      profile=['start']*n,missing_red=[0])
        states = screen['states']
        states[120],states[292],states[636] = 'pause','off','back'
        states[320:584] = ['hold']*264
        self.assertEqual(checks(TAGS[1],screen),[])
        for i,key in ((120,'other'),(292,'other'),(317,'back'),(573,'unsure'),(636,'other')):
            original,states[i] = states[i],key
            self.assertTrue(checks(TAGS[1],screen))
            states[i] = original
        screen['profile'][511] = 'end'
        self.assertTrue(checks(TAGS[1],screen))
        screen['profile'][511] = 'start'
        screen['missing_red'].append(16)
        self.assertTrue(checks(TAGS[1],screen))

    def test_published_run(self):
        folder = Path('docs/measurements/far-branch')
        data = json.loads((folder/'report.json').read_text())
        self.assertLessEqual(data['skew_ms'],250)
        self.assertEqual(len({r['gpx'] for r in data['runs'].values()}),1)
        standard,unsure = templates(),question()
        for tag,base in zip(TAGS,('return-guard','far-branch'),strict=True):
            run = data['runs'][tag]
            package = json.loads((folder.parent/base/'package.json').read_text())
            self.assertEqual(run['program'],package['programs']['field.prg']['sha256'])
            self.assertTrue(run['decoded']['timing_agrees'] and run['fit']['crc'])
            self.assertTrue(run['stored_drift_s'])
            self.assertEqual(run['decoded']['laps'],2)
            self.assertEqual(run['decoded']['pauses'],1)
            self.assertIn(tag+' 缺少有效心率或步频',data['issues'])
            self.assertFalse(run['operations']['extra'] or run['operations']['missing'])
            self.assertEqual(data['memory'][tag]['samples'],4*SECONDS)
            self.assertEqual(data['memory'][tag]['unknown'],0)
            screen = run['screen']
            self.assertEqual(len(screen['states']),4*SECONDS)
            for t in (76,146):
                window = run['map_changes'][str(t)]
                self.assertEqual(transition(window['rows'],t),window['change'])
                for row in window['rows']:
                    self.assertEqual(row['ms'],screen['frame_ms'][row['frame']])
            for i in SHOTS:
                self.assertEqual(screen['screens_ms'][str(i)],screen['frame_ms'][4*i])
                with Image.open(folder/f'{tag}-{i}.png') as im:
                    self.assertEqual(state(im,standard,unsure),screen['states'][4*i])
                    self.assertEqual(marker(im),screen['profile'][4*i])
            if tag==TAGS[0]:
                self.assertIn('back',interval(screen,'states',76,146))
                self.assertIn('end',interval(screen,'profile',76,146))
                self.assertIn(tag+' 在正确返回前显示 ON ROUTE',data['issues'])
            else:
                self.assertEqual(checks(tag,screen),[])
