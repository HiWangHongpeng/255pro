import json
from pathlib import Path
from unittest import TestCase
import xml.etree.ElementTree as ET

from PIL import Image,ImageDraw

from tools.beijing import Grid,layer
from tools.beijing_build import identity
from tools.beijing_hd import Detail,NX,NY,SIDE,OFFSET
from tools.beijing_trial import SITES,SECONDS,HOLD,playback,score,seam_point
from tools.beijing_report import render


class Beijing(TestCase):
    def test_grid(self):
        for scale in (12,24):
            grid = Grid(scale)
            for _,x,y in SITES:
                px,py = grid.point(x,y)
                self.assertTrue(0<=px<grid.cols*256 and 0<=py<grid.rows*256)
        city = Detail()
        self.assertTrue(city.includes(116.39747,39.90872))
        self.assertFalse(city.includes(117.1150,40.1420))
        self.assertFalse(city.includes(116.096,39.9))
        self.assertFalse(city.includes(114.18,22.31))
        self.assertEqual(sum(city.includes(x,y,155) for _,x,y in SITES),12)
        self.assertEqual(city.point(116.095,40.145),(0,0))

    def test_roads(self):
        self.assertEqual(layer({'highway':'primary'}),7)
        self.assertEqual(layer({'highway':'steps'}),4)
        self.assertEqual(layer({'natural':'water'}),2)
        self.assertIsNone(layer({'highway':'path','access':'private'}))
        self.assertIsNone(layer({'highway':'construction'}))
        self.assertIsNone(layer({'highway':'service','service':'parking_aisle'}))

    def test_own_beta(self):
        with self.assertRaises(ValueError):
            identity('bad-id')
        for name in ('field.xml','app.xml'):
            with self.assertRaises(ValueError):
                identity(ET.parse(name).find('{*}application').get('id'))

    def test_synthetic_input(self):
        samples = ET.fromstring(playback()).findall('.//{*}trkpt')
        self.assertEqual(len(samples),SECONDS+5)
        for i,(_,lon,lat) in enumerate(SITES):
            for p in samples[i*HOLD:i*HOLD+HOLD]:
                self.assertEqual((float(p.get('lon')),float(p.get('lat'))),(lon,lat))

    def test_blank_and_moved_map(self):
        im = Image.new('RGB',(260,260))
        self.assertIsNone(score(im,im))
        ImageDraw.Draw(im).line((0,100,259,100),fill='white',width=2)
        self.assertEqual(score(im,im),1)
        moved = Image.new('RGB',(260,260))
        moved.paste(im,(0,5))
        self.assertEqual(score(moved,im),0)

    def test_simulator_evidence(self):
        root=Path('docs/measurements/beijing')
        groups=[]
        for mode in ('standard','lite','hd'):
            folder=root/mode
            data=json.loads((folder/'report.json').read_text())
            trial=json.loads((folder/'trial.json').read_text())
            self.assertLessEqual(data['tiles']+1,2047)
            self.assertEqual(trial['frames'],4*SECONDS)
            self.assertTrue(trial['fit']['crc'] and trial['decoded']['timing_agrees'])
            self.assertEqual(trial['decoded']['pauses'],1)
            self.assertTrue(trial['decoded']['actions']['manual'])
            self.assertEqual(trial['memory']['unknown'],0)
            self.assertEqual(trial['memory']['samples'],4*SECONDS)
            self.assertEqual(trial['missing_red'],[])
            if mode=='hd':
                self.assertEqual(data['tiles'],data['interior_tiles']+NX*NY)
                self.assertLess(data['cols']*data['rows'],OFFSET)
                self.assertEqual(data['tile_size'],SIDE)
            for i,point in enumerate(trial['sites']):
                self.assertEqual(point['name'],SITES[i][0])
                self.assertGreaterEqual(point['match'],.90)
                self.assertTrue(point['red'])
                with Image.open(folder/f'bj-{i:02}.png') as im:
                    self.assertEqual(im.getpixel((130,130)),(255,0,0))
            groups.append((mode,folder))
        page=render(groups)
        self.assertEqual(page.count('<img '),len(SITES)*len(groups))
        self.assertNotIn('<script',page)

    def test_urban_seam(self):
        grid = Detail()
        path = [grid.point(*seam_point(i)) for i in range(SECONDS+5)]
        self.assertEqual(path[48],(17*SIDE,17*SIDE))
        self.assertEqual(path[48][0]-path[0][0],36)
        self.assertEqual(len(set(y for x,y in path)),1)
        self.assertTrue(all(0<=b[0]-a[0]<=1 for a,b in zip(path,path[1:])))
        points=ET.fromstring(playback('seam')).findall('.//{*}trkpt')
        self.assertEqual([(float(p.get('lon')),float(p.get('lat'))) for p in points],
                         [seam_point(i) for i in range(SECONDS+5)])

    def test_urban_seam_evidence(self):
        root=Path('docs/measurements/beijing')
        data=json.loads((root/'crossing/trial.json').read_text())
        hd=json.loads((root/'hd/trial.json').read_text())
        self.assertEqual((data['iq'],data['prg']),(hd['iq'],hd['prg']))
        self.assertTrue(data['fit']['crc'] and data['decoded']['timing_agrees'])
        self.assertEqual(data['memory']['unknown'],0)
        self.assertFalse(data['missing_red'])
        samples=data['seam']['samples']
        self.assertEqual(data['seam']['confirmed'],len(samples))
        self.assertEqual([x[0] for x in samples],list(range(16,SECONDS*4)))
        self.assertTrue(all(x[3]>=.90 for x in samples))
        self.assertGreater(samples[-1][4],0)
        self.assertEqual(sorted(set(x[2] for x in samples)),list(range(-34,36)))
        self.assertEqual(data['seam']['backwards'],0)
