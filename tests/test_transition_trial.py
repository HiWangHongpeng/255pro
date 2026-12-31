import json
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image

from tools.replay_gaps import motion_ranges
from tools.transition_trial import TAGS,SHOTS,SECONDS,LEFT,RIGHT,assess,interpolate,offsets


class Transition(unittest.TestCase):
    def test_interpolation(self):
        root = ET.Element('gpx',xmlns='http://www.topografix.com/GPX/1/1')
        seg = ET.SubElement(ET.SubElement(root,'trk'),'trkseg')
        for i in range(90):
            p = ET.SubElement(seg,'trkpt',lat=str(2*(i>=RIGHT)),lon=str(1+(i>=RIGHT)))
            ET.SubElement(p,'time').text = str(i)
        pts = ET.fromstring(interpolate(ET.tostring(root))).findall('.//{*}trkpt')
        self.assertEqual(len(pts),90)
        for i,p in enumerate(pts):
            v = min(1,max(0,(i-LEFT)/20))
            self.assertAlmostEqual(float(p.get('lon')),1+v)
            self.assertAlmostEqual(float(p.get('lat')),2*v)
            self.assertEqual(p.findtext('{*}time'),str(i))

    def test_peaks(self):
        a,b,c = (0,0),(0,.0001),(0,.0003)
        rows = [dict(elapsed_s=2,candidates=[0,1,2]),dict(elapsed_s=9,candidates=[2,3,4])]
        gap = dict(start_s=2,end_s=9,paused_s=0)
        def limits(route):
            return motion_ranges(route,rows,[gap],steps=True)[0]
        mixed = limits([a,a,b,b,c])
        self.assertEqual(mixed['peak_step_m'],[0,22.24])
        self.assertEqual(mixed['changed_s'],[0,2])
        self.assertEqual(mixed['repeated_s'],[0,2])
        self.assertEqual(mixed['pairs'],9)
        self.assertEqual(limits([b]*5)['peak_step_m'],[0,0])
        rows[0]['candidates'] = [0,1]
        rows[1]['candidates'] = [3,4]
        self.assertEqual(limits([a,a,a,c,c])['changed_s'],[1,1])
        self.assertEqual(limits([a,a,a,c,c])['peak_step_m'],[33.36,33.36])
        gap['paused_s'] = 2
        self.assertIsNone(limits([a,a,a,c,c]))

    def test_offsets(self):
        rgb = np.zeros((260,260,3),np.uint8)
        y,x = np.random.default_rng(42).integers(60,194,(2,1250))
        rgb[y,x] = (0,255,255)
        ims = [Image.fromarray(np.roll(rgb,(-dy,-dx),axis=(0,1))) for dx,dy in [(3,15),(-24,24)]]
        blank = Image.new('RGB',(260,260))
        a,b,c = offsets(Image.fromarray(rgb),ims+[blank])
        self.assertEqual(a,dict(shift_px=[3,15],fraction=1))
        self.assertEqual(b,dict(shift_px=[-24,24],fraction=1))
        self.assertIsNone(c['shift_px'])
        with self.assertRaises(ValueError):
            list(offsets(blank,ims))

    def test_control_ready(self):
        with patch('ctypes.CDLL'):
            ready = runpy.run_path('tests/stop_display.py')['ready']
        def capture(x,y,w,h):
            black = bytes(4)
            white = bytes([255]*4)
            if x==140:
                return white*count+black*(w*h-count)
            n = {905:321,867:92}.get(x,0)
            return black*n+white*(w*h-n)
        with patch.dict(ready.__globals__,capture=capture):
            for count,expected in ((0,False),(992,True),(3780,False)):
                self.assertEqual(ready(True),expected)
                self.assertFalse(ready())

    def test_source_window(self):
        from tools.transition_trial import source_window
        rows = [dict(elapsed_s=78,candidates=[77]),dict(elapsed_s=78,candidates=[75,78]),
                dict(elapsed_s=79,candidates=[78]),dict(elapsed_s=57,candidates=[]),
                dict(elapsed_s=54,candidates=[53,54])]
        self.assertEqual(source_window(rows),rows[:2])

    def test_recorded(self):
        root = Path('docs/measurements/transition')
        data = json.loads((root/'report.json').read_text())
        self.assertLessEqual(data['skew_ms'],250)
        known = json.loads((root.parent/'return-guard/report.json').read_text())['runs']['return-new']
        control = json.loads((root.parent/'pulse/report.json').read_text())['runs']['pulse-control']
        self.assertEqual(len({r['decoded']['sha256'] for r in data['runs'].values()}),4)
        for tag in TAGS:
            r = data['runs'][tag]
            kind,field = tag.split('-')
            self.assertEqual(r['program'],(known if field=='map' else control)['program'])
            self.assertEqual(r['gpx'],data['runs'][kind+'-map']['gpx'])
            self.assertEqual(r['gpx']==known['gpx'],kind=='jump')
            self.assertTrue(r['fit']['crc'] and r['decoded']['timing_agrees'])
            self.assertFalse(r['operations']['missing'] or r['operations']['extra'])
            self.assertEqual((r['decoded']['laps'],r['decoded']['pauses']),(2,1))
            self.assertEqual((data['memory'][tag]['samples'],data['memory'][tag]['unknown']),(4*SECONDS,0))
            self.assertEqual(assess(tag,r['screen']),[])
            section = r['segment']
            if kind=='jump':
                gap, = section['gaps']
                self.assertEqual([gap['start_s'],gap['end_s']],[59,77])
                self.assertEqual(gap['input_motion']['changed_s'],[1,1])
                self.assertEqual(gap['input_motion']['peak_step_m'],[92.29,92.29])
            else:
                self.assertFalse(section['gaps'])
                exact = [p for p in section['by_input'] if len(p['candidates'])==1]
                self.assertEqual([p['candidates'][0] for p in exact],[57,62,67,72,77])
                shift = 1 if field=='map' else 0
                self.assertEqual([p['elapsed_s']-p['candidates'][0] for p in exact],[shift]*5)
            if field=='map':
                track = r['screen']['track']
                self.assertEqual(len(track),29)
                shifts = {tuple(p['shift_px']) for p in track if 57<=p['second']<=76}
                self.assertEqual(len(shifts),1 if kind=='jump' else 20)
                def image(i):
                    with Image.open(root/f'{tag}-{i}.png') as im:
                        return im.convert('RGB')
                indices = [i for i in SHOTS if 52<=i<=80]
                for i,row in zip(indices,offsets(image(20),map(image,indices)),strict=True):
                    self.assertEqual(row['shift_px'],track[i-52]['shift_px'])
                    self.assertEqual(row['fraction'],track[i-52]['fraction'])
