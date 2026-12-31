import json
from pathlib import Path
from types import SimpleNamespace as Item
from unittest import TestCase
from unittest.mock import patch
import xml.etree.ElementTree as ET

import numpy as np

from tools.fit_elevation import summary
from tools.sim_elevation import with_heights


def read(rows,windows=((0,60000),),declared=1):
    records=[Item(timestamp=t*1000,altitude=h,enhanced_altitude=other[0] if other else None)
             for t,h,*other in rows]
    sess=Item(num_laps=declared,total_ascent=23,total_descent=None)
    return summary(records,windows,[sess],sess)


class Heights(TestCase):
    def test_average_not_applied(self):
        row=read([(1,3,0),(3,2.2),(4,-2.4),(5,-1.8)])
        self.assertEqual((row['up_m'],row['down_m']),(2.8,4.6))
        self.assertEqual(row['min_m'],-2.4)
        self.assertEqual(row['max_m'],2.2)
        self.assertEqual(row['largest'],dict(at_s=3,span_s=1,change_m=-4.6))
        self.assertEqual(row['lap_ascent_m'],23)
        self.assertIsNone(row['lap_descent_m'])
        self.assertIsNone(read([(1,0)],declared=2)['lap_ascent_m'])

    def test_none_and_zero(self):
        row=read([(1,None),(3,None)])
        self.assertEqual((row['missing'],row['samples']),(2,0))
        self.assertTrue(all(row[k] is None for k in ('min_m','max_m','up_m','down_m','largest')))
        flat=read([(1,0),(6,0)])
        self.assertEqual((flat['up_m'],flat['down_m'],flat['seconds']),(0,0,5))

    def test_skip_crossing_missing_long_and_duplicate(self):
        row=read([(0,10),(1,250),(2,None),(3,42),(4,96),(4,26),(5,11),(11,9),(16,12)],
                 ((0,500),(1000,18000)))
        self.assertEqual((row['pairs'],row['seconds'],row['up_m'],row['down_m']),(1,5,3,0))
        self.assertEqual(row['missing'],1)

    def test_first_tie(self):
        row=read([(0,-18),(2,9688.8),(4,-18)])
        self.assertEqual(row['largest'],dict(at_s=0,span_s=2,change_m=9706.8))

    def test_reject_changes(self):
        root=ET.Element('gpx',creator='FR255 Pro simulator',xmlns='http://www.topografix.com/GPX/1/1')
        seg=ET.SubElement(ET.SubElement(root,'trk'),'trkseg')
        for i in range(2):
            point=ET.SubElement(seg,'trkpt',lat='40',lon=str(116.25+i/2))
            ET.SubElement(point,'time').text=f'2025-01-01T00:00:0{i}Z'
        raw=ET.tostring(root)
        fake=Path('test.hgt.gz')
        meta={'inputs':{fake.name:'hash'}}
        cache=Path('cache')
        with patch('tools.sim_elevation.mosaic',return_value=(
                np.array([[10,30],[10,30]]),[116,39,117,41],[fake])),patch('tools.sim_elevation.digest',return_value='hash'):
            result=with_heights(raw,meta,cache)
            values=[p.text for p in ET.fromstring(result).findall('.//{*}ele')]
            self.assertEqual(values,['15.00','25.00'])
            for bad in (result,raw.replace(b'simulator',b'private'),raw.replace(b'40"',b'nan"')):
                with self.assertRaises(ValueError):
                    with_heights(bad,meta,cache)
            with self.assertRaisesRegex(ValueError,'来源'):
                with_heights(raw,{'inputs':{}},cache)


class SimulatorEvidence(TestCase):
    root=Path('docs/measurements/beijing/height')

    def test_inputs_and_programs(self):
        from tools.combined_review import verify
        from tools.height_trial import model
        data=json.loads((self.root/'report.json').read_text())
        prior=json.loads((self.root.parent/'relief/combined/report.json').read_text())
        verify(data)
        self.assertEqual(data['iq'],prior['iq'])
        self.assertEqual(data['prior_playback'],prior['playback'])
        self.assertNotEqual(data['playback'],prior['playback'])
        self.assertLessEqual(data['three_skew_ms'],500)
        for k in ('map','control'):
            self.assertEqual(data[k]['prg'],prior[k]['prg'])
            self.assertEqual(data['prior'][k]['decoded'],prior[k]['decoded'])
            self.assertEqual(data['prior'][k]['height']['ascent_m'],49028)
            self.assertEqual(data[k]['summary_input'],data[k]['lap_inputs'][0])
            self.assertNotEqual(data[k]['summary_input'],data[k]['lap_inputs'][-1])
        self.assertEqual(data['control']['prg'],data['single']['prg'])
        self.assertEqual(data['single']['decoded']['laps'],1)
        self.assertEqual(data['single']['summary_input'],data['single']['lap_inputs'][-1])
        for k in ('map','control','single'):
            h=data[k]['height']
            self.assertEqual(h['compared'],data[k]['timer_gps'])
            self.assertLessEqual(model(h['rows'])['max_abs_m'],.11)
            self.assertGreater(h['max_abs_m'],1000)

    def test_fixed_levels(self):
        from tools.height_trial import model
        data=json.loads((self.root/'levels.json').read_text())
        self.assertLessEqual(data['skew_ms'],500)
        def points(k):
            row=data[k]
            self.assertTrue(row['crc'] and row['decoded']['timing_agrees'])
            self.assertEqual(model(row['height']['rows']),dict(samples=31,max_abs_m=0))
            return {tuple(p):(h,ref) for _,p,h,ref in row['height']['rows'] if ref is not None}
        a,b=points('base'),points('raised')
        self.assertEqual(a.keys(),b.keys())
        self.assertEqual(len({ref for h,ref in a.values()}),6)
        for k in a:
            self.assertEqual(b[k][1]-a[k][1],500)
            self.assertEqual(b[k][0]-a[k][0],100)

    def test_simulator_probe(self):
        data=json.loads((self.root/'probe.json').read_text())
        a,b=data['terrain'],data['probe']
        self.assertEqual(a['program'],b['program'])
        self.assertNotEqual(a['playback'],b['playback'])
        self.assertEqual(a['fixes'],b['fixes'])
        self.assertEqual(a['height']['compared'],31)
        self.assertGreater(a['height']['max_abs_m'],1000)
        self.assertEqual(b['height']['compared'],31)
        self.assertLessEqual(b['height']['max_abs_m'],.1)
        for x,y in zip(a['height']['rows'],b['height']['rows'],strict=True):
            self.assertEqual(x[:2],y[:2])
            self.assertEqual(x[3],y[3])
            if y[3] is not None:
                self.assertLessEqual(abs(y[2]-y[3]),.101)
