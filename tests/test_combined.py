import copy
import json
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

from PIL import Image,ImageDraw
import numpy as np

from bundle import PROJECT,verify_map
from maps import compile_map,export,tracks
from prepare import prepare
from tools.combined_build import compatible,coverage
from tools.combined_review import delay,hits,identify,region,long_gaps
from tools.combined_trial import approach,SECONDS


class Combined(unittest.TestCase):
    def setUp(self):
        known=PROJECT/'docs/measurements/beijing'
        self.base=json.loads((known/'full/report.json').read_text())
        self.report=json.loads((known/'routes/ring/package.json').read_text())

    def test_matching_sources(self):
        compatible(self.base,self.report)
        for k in ('beijing.osm.pbf','beijing.poly','N39E116.hgt.gz'):
            bad=copy.deepcopy(self.report)
            bad['inputs'][k]='changed'
            with self.assertRaisesRegex(ValueError,'来源'):
                compatible(self.base,bad)
        for change in ({'mpp':12},{'detail':{}},{'dem':{'interval_m':20}}):
            with self.assertRaisesRegex(ValueError,'底图'):
                compatible({**self.base,**change},self.report)

    def test_missing_city_tile(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            tiles=base/'tiles'
            tiles.mkdir()
            (tiles/'bitmaps.xml').write_text('<drawables><bitmap id="b0"/></drawables>')
            bounds=[115.381,41.09,115.39,41.099]
            with self.assertRaisesRegex(ValueError,'缺块'):
                coverage(base,bounds)
            (tiles/'b0.png').touch()
            self.assertEqual(coverage(base,bounds),[0])
            with self.assertRaisesRegex(ValueError,'缺块'):
                coverage(base,[115.381,41.06,115.39,41.099])
            with self.assertRaisesRegex(ValueError,'网格'):
                coverage(base,[115.37,41.09,115.39,41.099])

    def test_combined_report(self):
        base=dict(resource_sha256=self.base['resource_sha256'],tiles=1947,mpp=4,
                  interval_m=40,overlay_segments=self.report['layers']['route'])
        verify_map(dict(self.report,basemap=base))
        for change in ({'tiles':2047},{'mpp':24},{'interval_m':120},{'resource_sha256':'abc'},
                       {'overlay_segments':0}):
            with self.assertRaisesRegex(ValueError,'叠加'):
                verify_map(dict(self.report,basemap={**base,**change}))

    def test_requires_beta(self):
        with self.assertRaisesRegex(ValueError,'beta'):
            prepare(None,250,True,False,basemap=Path('missing'))
        with self.assertRaisesRegex(ValueError,'底图目录'):
            prepare(None,250,True,True,target='field',beta=True,basemap=Path('missing'))

    def test_overlay_preserves_route_and_labels(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            dem=root/'test.npz'
            np.savez(dem,z=np.arange(121).reshape(11,11),bounds=[119.99,29.99,120.01,30.01])
            gpx=PROJECT/'demo/route.gpx'
            route=next(tracks(gpx))
            params,tiles=compile_map(gpx,dem,PROJECT/'demo/roads.osm',20,8)
            # 额外标注验证没有青线的块仍可显示高程。
            tiles[(30,30)]=[]
            tiles.labels[(30,30)]=(24,36,240)
            export(params,tiles,route,dem,root,overlay=True)
            info=ET.parse(root/'tiles/tiles.xml').getroot()
            values=[json.loads(node.text) for node in info]
            self.assertIn([],values)
            self.assertEqual([v for lines in values for v in lines],
                             [v for lines in tiles.values() for v in lines if v>>28==3])
            self.assertEqual(len(ET.parse(root/'tiles/bitmaps.xml').getroot()),0)
            self.assertFalse(list((root/'tiles').glob('*.png')))
            src=(root/'generated/Offline.mc').read_text()
            self.assertNotIn('Rez.Drawables',src)
            self.assertIn('key==300030',src)

    def test_repeated_fixes(self):
        route=[(116,40),(116.0001,40),(116,40)]
        self.assertEqual(hits((40,116),route),[0,2])
        self.assertEqual(hits((40,116.0001),route),[1])
        self.assertFalse(hits(None,route))

    def test_no_guessing_by_time(self):
        a=Image.new('RGB',(260,260))
        ImageDraw.Draw(a).rectangle((66,88,86,117),fill='white')
        v=region(a)
        self.assertEqual(identify(a,([[4],[5]],np.stack([v,v]))),([],None))
        b=a.copy()
        ImageDraw.Draw(b).line((40,100,190,100),fill='cyan',width=3)
        self.assertEqual(identify(b,([[5,12],[9]],np.stack([v,v*0]))),([5,12],1.0))
        r=delay([[0,5450,[5]],[1,5620,[5]],[2,6630,[6,8]]],[[5],[6,8],[12],[28]])
        self.assertEqual(r['eligible'],2)
        self.assertEqual(r['missing'],[12])
        self.assertEqual(r['p95_ms'],450)

    def test_gap_inputs(self):
        row=dict(timers=[[0,10],[15,50]],fixes=[[2,[1]],[9,[8]],[16,[15]],[21,[20]],
                                                [27,[26,36]],[33,[32]],[41,[40]]])
        gaps=long_gaps(row,{2,3,4,32,40},{6,12,34})
        self.assertEqual([r['input_s'] for r in gaps],[[1,8],[32,40]])
        self.assertEqual(gaps[0]['other_fit'],[2,3,4])
        self.assertEqual(gaps[1]['other_fit'],[])
        self.assertEqual(gaps[1]['screen'],[34])

    def test_approach(self):
        raw,_,gap=approach(PROJECT/'demo/route.gpx',500)
        self.assertEqual(len(ET.fromstring(raw).findall('.//{*}trkpt')),SECONDS+6)
        self.assertGreaterEqual(gap[0],300)
        self.assertGreaterEqual(min(gap[:45]),70)
        self.assertLess(gap[-1],7)

    def test_simulator_pair(self):
        from tools.combined_review import verify
        for key in ('ring','xishan'):
            root=PROJECT/'docs/measurements/beijing/combined'/key
            result=json.loads((root/'report.json').read_text())
            package=json.loads((root/'package.json').read_text())
            verify_map(package)
            compatible(self.base,package)
            verify(result)
            self.assertEqual(result['map']['prg'],package['programs']['field.prg']['sha256'])
            self.assertEqual(result['iq'],package['beta']['sha256'])
            self.assertEqual(result['base']['resource_sha256'],self.base['resource_sha256'])
            self.assertEqual(result['route'],package['gpx'])
            self.assertLess(result['map']['memory']['max_displayed_kB'],205)
            self.assertEqual(result['map']['screen']['delay']['eligible'],
                             result['map']['screen']['delay']['matched']+
                             len(result['map']['screen']['delay']['missing']))
            with self.assertRaises(ValueError):
                verify(dict(result,play_skew_ms=501))
            bad=copy.deepcopy(result)
            bad['map']['screen']['free_title']=0
            with self.assertRaises(ValueError):
                verify(bad)
