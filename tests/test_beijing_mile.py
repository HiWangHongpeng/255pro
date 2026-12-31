"""全市版连续回放的实验设计、原始观测与报告一致性。"""
from hashlib import sha256
import json
from pathlib import Path
from unittest import TestCase
import xml.etree.ElementTree as ET

from tools.beijing_mile import (SECONDS,SLOTS,compare_gaps,plan,playback,point,sample_id,verify)


class BeijingMile(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root=Path('docs/measurements/beijing/mile')
        cls.data=json.loads((cls.root/'report.json').read_text())

    def test_inputs(self):
        source=playback()
        self.assertEqual(sha256(source).hexdigest(),self.data['gpx'])
        pts=ET.fromstring(source).findall('.//{*}trkpt')
        self.assertEqual(len(pts),SECONDS+5)
        for i,p in enumerate(pts):
            position=float(p.get('lat')),float(p.get('lon'))
            self.assertEqual(sample_id(position),i)
        self.assertIsNone(sample_id(None))
        with self.assertRaises(ValueError):
            sample_id(point(SECONDS+5)[::-1])
        with self.assertRaises(ValueError):
            sample_id((40,116))

    def test_recording_windows(self):
        # 相同屏幕多帧只计一次，不计端点，也不对时间过短的区间作判断。
        gaps=compare_gaps([[0,0],[2,2],[6,6]],[1,2,3,3,5,6])
        self.assertEqual(gaps,[dict(start_s=2,end_s=6,seconds=4,start_input=2,
                                    end_input=6,shown_between=2)])

    def test_four_runs(self):
        r=self.data
        verify(r)
        full=json.loads((self.root.parent/'full/trial.json').read_text())
        self.assertEqual(r['programs']['map'],full['prg'])
        self.assertNotEqual(r['programs']['control'],full['prg'])
        self.assertEqual(len({r[k]['decoded']['sha256'] for k in SLOTS}),4)
        for slot in SLOTS:
            s=r[slot]
            self.assertEqual(set(plan(slot)),set(s['actions_ms']))
            self.assertEqual(len(s['fixes']),s['timer_gps'])
            self.assertEqual(len(s['decoded']['actions']['distance']),int(slot.startswith('auto-')))
            self.assertEqual(s['lap_inputs'][0],s['summary_input'])
            self.assertEqual(s['lap_inputs'][-1],s['fixes'][-1][1])
            t=s['decoded']['actions']['manual'] or s['decoded']['actions']['distance']
            self.assertEqual(s['end_trace']['positions'],sum(a>t[0] for a,_ in s['fixes']))
            self.assertGreater(s['distance_m'],1.25*r['planned_m'])

    def test_screens(self):
        for mode in ('manual','auto'):
            slot=mode+'-map'
            rows=json.loads((self.root/f'{slot}-frames.json').read_text())
            s=self.data[slot]
            self.assertEqual(len(rows),s['screen']['matched'])
            shown=[i for _,_,i,q,red in rows if red and q>=.90]
            self.assertEqual(shown,sorted(shown))
            self.assertEqual(sorted(set(shown)),s['screen']['shown'])
            self.assertEqual(compare_gaps(s['fixes'],shown),s['gaps_over_2s'])
            a,b=({i for t,i in self.data[mode+'-'+k]['fixes']} for k in ('map','control'))
            self.assertEqual(self.data[mode],dict(shared=len(a&b),only_map=len(a-b),only_control=len(b-a)))
