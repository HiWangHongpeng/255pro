import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np
from PIL import Image,ImageDraw

from bundle import PROJECT,summary,verify_map
from tools.beijing import paint,contour_color,palette_for
from tools.beijing_relief import changes
from tools.beijing_viewer import examples
from tools.combined_build import compatible,interval_for

ROOT=PROJECT/'docs/measurements/beijing'


class Relief(unittest.TestCase):
    def test_order(self):
        ways={k:[] for k in (1,2,4,5,6,7)}
        ways[1]=[[(1,1),(8,1),(8,8),(1,8),(1,1)]]
        for k in (2,4,7):
            ways[k]=[[(k,0),(k,9)]]
        for interval in (20,40):
            image=Image.new('P',(10,10))
            draw=ImageDraw.Draw(image)
            def topo():
                draw.line((0,2,9,2),contour_color(interval,200))
                draw.line((0,6,9,6),contour_color(interval,240))
            paint(draw,ways,topo,interval)
            for k in (2,4,7):
                self.assertEqual(image.getpixel((k,2)),k)
            self.assertEqual(image.getpixel((3,2)),8 if interval==20 else 1)
            self.assertEqual(image.getpixel((3,6)),3 if interval==20 else 1)
            self.assertEqual(image.getpixel((0,2)),8 if interval==20 else 3)
            self.assertEqual(image.getpixel((0,6)),3)
            self.assertEqual(image.getpixel((3,3)),1)

    def test_changes(self):
        a=np.arange(8)
        self.assertEqual(changes(a,np.array([3,8,2,8,4,5,6,7])),
                         dict(add_on_black=1,add_on_park=1,highlighted=1,changed=1))
        for x,y in ((4,8),(2,3),(3,0),(7,6),(0,4)):
            b=a.copy()
            b[x]=y
            with self.assertRaises(ValueError):
                changes(a,b)

    def test_interval(self):
        meta=json.loads((ROOT/'full/report.json').read_text())
        pkg=json.loads((ROOT/'combined/xishan/package.json').read_text())
        compatible(meta,pkg)
        meta['dem']['interval_m']=20
        with self.assertRaises(ValueError):
            interval_for(meta)
        meta['palette']=palette_for(20)
        with self.assertRaises(ValueError):
            compatible(meta,pkg)
        pkg['interval_m']=20
        with self.assertRaises(ValueError):
            verify_map(pkg)
        pkg['basemap']['interval_m']=20
        verify_map(pkg)
        compatible(meta,pkg)
        self.assertIn('等高距 20 米',summary(pkg))
        del pkg['basemap']
        verify_map(pkg)
        pkg['interval_m']=10
        with self.assertRaises(ValueError):
            verify_map(pkg)

    def test_only_public_samples(self):
        self.assertEqual(examples(None),[])
        with TemporaryDirectory() as d:
            (Path(d)/'xishan.gpx').write_text('<gpx/>')
            with self.assertRaisesRegex(ValueError,'公开样本'):
                examples(Path(d))

    def test_cli_interval(self):
        from prepare import prepare
        for bad in (True,20.0,0,10,120):
            with self.assertRaisesRegex(ValueError,'等高距'):
                prepare(None,250,True,False,interval=bad)
        with TemporaryDirectory() as d:
            folder=Path(d)
            (folder/'tiles').mkdir()
            (folder/'tiles/bitmaps.xml').touch()
            (folder/'report.json').write_bytes((ROOT/'full/report.json').read_bytes())
            with self.assertRaisesRegex(ValueError,'等高距'):
                prepare(None,250,True,True,target='field',beta=True,basemap=folder,interval=20)

    def test_reference(self):
        from tools.hk_contours import errors
        a=np.array([20,40,60,80,100])
        b=np.array([0,30,59,89,121])
        stats=errors(a,b)
        self.assertEqual(stats['above_20m'],1)
        self.assertEqual(stats['above_10m'],2)
        self.assertEqual(stats['p95_abs_m'],21)
        self.assertEqual(stats['zero_reference'],1)
        with self.assertRaises(ValueError):
            errors(a,np.zeros_like(b))
        with self.assertRaises(ValueError):
            errors(a,b[:-1])

    def test_pair_by_input(self):
        from tools.contour_player import pairs
        def fixture(step,rows):
            return dict(playback='same',route='xishan',base=dict(interval_m=step),
                        map=dict(screen=dict(delay=dict(first_ms=rows,matched=len(rows)))))
        a=fixture(40,[(9,9812),(11,11601)])
        b=fixture(20,[(9,10219),(10,11337)])
        self.assertEqual(pairs(a,b),[(9,9812,10219)])
        for bad in (dict(b,playback='another'),dict(b,route='other'),fixture(40,[(9,9000)]),
                    fixture(20,[(9,8000)]),fixture(20,[(5,5412)]),fixture(20,[(9,9000),(9,9001)])):
            with self.assertRaises(ValueError):
                pairs(a,bad)

    def test_relief_evidence(self):
        folder=ROOT/'relief'
        city=json.loads((folder/'city/report.json').read_text())
        old=json.loads((ROOT/'full/report.json').read_text())
        diff=json.loads((folder/'changes.json').read_text())
        self.assertEqual(diff['resources'],[old['resource_sha256'],city['resource_sha256']])
        self.assertEqual(diff['tiles'],city['tiles'])
        self.assertEqual(interval_for(city),20)
        self.assertEqual(diff['old_contours'],old['pixels']['3'])
        self.assertEqual(diff['new_contours'],city['pixels']['3']+city['pixels']['8'])
        self.assertEqual(diff['add_on_park']+diff['add_on_black'],diff['new_contours']-diff['old_contours'])
        for k in ('2','4','5','6','7'):
            self.assertEqual(old['pixels'][k],city['pixels'][k])
        terrain=json.loads((folder/'terrain.json').read_text())
        self.assertTrue(terrain['climbs']['main']['within_all'])
        self.assertEqual(terrain['fine']['above_20m'],len(terrain['outliers']))
        self.assertEqual(terrain['fine']['labels'],json.loads((folder/'hk/package.json').read_text())['contour_labels'])
        self.assertTrue(all(abs(p['landsd_m']-p['label_m'])>20 for p in terrain['outliers']))

    def test_release_evidence(self):
        from tools.combined_review import verify
        from tools.beijing_route_trial import verify as verify_small
        from tools.contour_player import pairs
        folder=ROOT/'relief'
        for name in ('combined','xishan','hk'):
            path=folder/name
            meta=json.loads((path/'package.json').read_text())
            stats=json.loads((path/'report.json').read_text())
            verify_map(meta)
            self.assertEqual(meta['interval_m'],20)
            self.assertEqual(meta['beta']['sha256'],stats['iq'])
            main=stats.get('map',stats)
            self.assertEqual(meta['programs']['field.prg']['sha256'],main['prg'])
            self.assertLess(main['memory']['max_displayed_kB'],205)
            if name=='combined':
                verify(stats)
                other=json.loads((ROOT/'combined/xishan/report.json').read_text())
                self.assertTrue(pairs(other,stats))
                self.assertEqual(stats['base'],meta['basemap'])
                self.assertEqual(stats['route'],meta['gpx'])
                compatible(json.loads((folder/'city/report.json').read_text()),meta)
            else:
                verify_small(stats)
                self.assertEqual(stats['gpx'],meta['gpx'])

    def test_city_measurements(self):
        folder=ROOT/'relief/city'
        a,b=[json.loads((path/'trial.json').read_text()) for path in (folder,folder/'crossing')]
        self.assertEqual((a['iq'],a['prg']),(b['iq'],b['prg']))
        self.assertEqual(len(a['sites']),18)
        for result in (a,b):
            self.assertTrue(result['fit']['crc'] and result['decoded']['timing_agrees'])
            self.assertFalse(result['decoded']['issues'] or result['missing_red'])
            self.assertEqual(result['memory']['unknown'],0)
            self.assertEqual(result['memory']['samples'],384)
            self.assertTrue(all(s['match']>=.90 and s['red'] for s in result['sites']))
        self.assertEqual(b['seam']['confirmed'],len(b['seam']['samples']))
        self.assertFalse(b['seam']['backwards'])
        self.assertGreaterEqual(b['east_match'],.90)
