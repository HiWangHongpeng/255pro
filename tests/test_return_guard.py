from pathlib import Path
import json
import runpy
from unittest import TestCase
from unittest.mock import patch
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image

from tools.drift_trial import marker
from tools.nav_trials import geometry
from tools.pulse_trial import templates
from tools.return_guard_trial import TAGS,SECONDS,SHOTS,checks,question,state,trajectory


class ReturnGuard(TestCase):
    def test_input(self):
        line = np.array([[0.,0.],[1.,0.]])
        with patch('tools.return_guard_trial.reference',return_value=(line,geometry(line),[0,111320])):
            pts = ET.fromstring(trajectory(None)).findall('.//{*}trkpt')
        self.assertEqual(len(pts),SECONDS+8)
        for i,x,y in ((0,351,0),(12,375,0),(53,375,51),(75,375,60),(76,51320,0),
                      (81,51330,0),(98,51324,0),(99,377,0),(118,415,0)):
            self.assertAlmostEqual(float(pts[i].get('lon'))*111320,x,places=3)
            self.assertAlmostEqual(float(pts[i].get('lat'))*111320,-y,places=3)

    def test_preflight(self):
        # 在没有 X11 的测试机上用 BGRX 色块检查黑屏和不完整的活动面板。
        with patch('ctypes.CDLL'):
            ready = runpy.run_path('tests/stop_display.py')['ready']
        black,white,yellow = (bytes((*rgb,0)) for rgb in ((0,0,0),(255,255,255),(0,170,255)))
        def capture(x,y,w,h):
            return (regions.get(x,b'') + background*(w*h))[:4*w*h]
        with patch.dict(ready.__globals__,capture=capture):
            regions,background = {},black
            self.assertFalse(ready())
            background = white
            regions = {905:black*321,867:black*92}
            self.assertFalse(ready())
            regions[180] = yellow*208
            self.assertTrue(ready())
            regions[867] = black*(96*20)
            self.assertFalse(ready())
            regions[867] = black*92
            regions[905] = black*(145*21)
            self.assertFalse(ready())

    def test_alerts(self):
        screen = dict(states=['other']*SECONDS,profile=['start']*SECONDS,missing_red=[0])
        states = screen['states']
        states[30],states[73],states[113] = 'pause','off','back'
        states[80:99] = ['hold']*19
        self.assertEqual(checks(TAGS[1],screen),[])
        for i,incorrect in ((30,'other'),(73,'other'),(78,'back'),(96,'unsure'),(113,'off')):
            previous,states[i] = states[i],incorrect
            self.assertTrue(checks(TAGS[1],screen))
            states[i] = previous
        screen['profile'][82] = 'end'
        self.assertTrue(checks(TAGS[1],screen))

    def test_recorded(self):
        folder = Path('docs/measurements/return-guard')
        data = json.loads((folder/'report.json').read_text())
        self.assertLessEqual(data['skew_ms'],250)
        self.assertEqual(len({r['gpx'] for r in data['runs'].values()}),1)
        standard,unsure = templates(),question()
        for tag,base in zip(TAGS,('drift','return-guard'),strict=True):
            r = data['runs'][tag]
            package = json.loads((folder.parent/base/'package.json').read_text())
            self.assertEqual(r['program'],package['programs']['field.prg']['sha256'])
            self.assertTrue(r['decoded']['timing_agrees'] and r['fit']['crc'])
            self.assertEqual(len(r['stored_drift_s']),10)
            self.assertEqual(r['decoded']['laps'],2)
            self.assertEqual(r['decoded']['pauses'],1)
            self.assertEqual(r['fit']['over_5s'],7)
            self.assertIn(tag+' 缺少有效心率或步频',data['issues'])
            self.assertFalse(r['operations']['extra'] or r['operations']['missing'])
            self.assertEqual(data['memory'][tag]['samples'],4*SECONDS)
            self.assertEqual(data['memory'][tag]['unknown'],0)
            s = r['screen']
            self.assertEqual(len(s['states']),SECONDS)
            for i in SHOTS:
                self.assertEqual(s['screens_ms'][str(i)],s['frame_ms'][i])
                with Image.open(folder/f'{tag}-{i}.png') as im:
                    self.assertEqual(state(im,standard,unsure),s['states'][i])
                    self.assertEqual(marker(im),s['profile'][i])
            if tag=='return-old':
                self.assertIn('back',s['states'][76:99])
                self.assertNotIn('back',s['states'][99:])
                self.assertIn(tag+' 在正确返回前显示 ON ROUTE',data['issues'])
            else:
                self.assertEqual(checks(tag,s),[])
