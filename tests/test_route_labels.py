import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from prepare import prepare
from tools.check_corridor import check_label_windows
from tools.route_labels import conflict,grid_samples,safe_box,score_mask,select


class RouteLabels(unittest.TestCase):
    def test_box_crosses_above_and_left(self):
        tiles = {(i,j):Image.new('RGB',(64,64)) for i in (-1,0) for j in (-1,0)}
        def at(i,j):
            return tiles.get((i,j))
        self.assertTrue(safe_box(at,0,0,5,6))
        self.assertFalse(safe_box(at,0,0,41,6))
        self.assertFalse(safe_box(at,0,0,5,51))
        for rgb in ('cyan','lime','white'):
            tiles[-1,-1].putpixel((47,58),Image.new('RGB',(1,1),rgb).getpixel((0,0)))
            self.assertFalse(safe_box(at,0,0,5,6))
        tiles.pop((-1,-1))
        self.assertFalse(safe_box(at,0,0,5,6))

    def test_png_verification(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            image = Image.new('RGB',(64,64))
            lookup = {str(i):i for i in (-10001,-10000,-1,0,1)}
            for name in lookup:
                image.save(path/(name+'.png'))
            labels = {0:(800<<12)+(6<<6)+5}
            check_label_windows(labels,lookup,path)
            with self.assertRaisesRegex(ValueError,'边界'):
                check_label_windows(labels,{'0':0},path)
            with self.assertRaisesRegex(ValueError,'相互遮挡'):
                check_label_windows({0:40,1:0},lookup,path)
            image.putpixel((47,58),(0,255,255))
            image.save(path/'-10001.png')
            with self.assertRaisesRegex(ValueError,'遮挡路线'):
                check_label_windows(labels,lookup,path)

    def test_coverage_before_quality(self):
        choices = [((0,0,2,3,100),(2,),7),((0,0,22,3,200),(1,),1),
                   ((2,1,20,3,100),(1,),3),((2,1,10,3,200),(2,),8)]
        want = {(0,0):(2,3,100),(2,1):(10,3,200)}
        self.assertEqual(select(choices),want)
        self.assertEqual(select(reversed(choices)),want)
        self.assertTrue(conflict(want,1,1,40,2))
        self.assertFalse(conflict(want,1,1,40,40))

    def test_offsets_and_guard(self):
        x,y = grid_samples([(0,0),(.0001,0)],(0,0,27830,27830))
        self.assertEqual(x.tolist(),[-128,-130,-130])
        self.assertEqual(y.tolist(),[-128]*3)
        mask = score_mask(np.array([31,32,92,93,0,0]),np.array([0,0,-42,-42,20,21]))
        self.assertEqual(mask.tolist(),[False,True,True,False,True,False])
        with self.assertRaises(ValueError):
            grid_samples([(0,0),(0,0)],(0,0,27830,27830))

    def test_reject_unchecked_background(self):
        with self.assertRaisesRegex(ValueError,'仅支持独立路线包'):
            prepare(None,250,True,False,basemap=Path('city'),route_labels=True)


class DisplayChecks(unittest.TestCase):
    data = Path('docs/measurements/beijing/route-labels')

    def test_reject_partial_number(self):
        from tools.route_label_review import label_pixels,numerals
        im = Image.new('RGB',(260,260))
        mask = numerals()[400]
        pixels = np.asarray(im).copy()
        digits = pixels[88:113,48:93]
        digits[mask] = (255,170,85)
        labels = {(1,1):(6,36,400)}
        count,found = label_pixels(Image.fromarray(pixels),(0,0),labels)
        self.assertEqual(found,[[70,100,400,count,True]])
        digits[mask.nonzero()[0][0],mask.nonzero()[1][0]] = 0
        self.assertEqual(label_pixels(Image.fromarray(pixels),(0,0),labels),(count-1,[]))

    def test_simulator_report(self):
        import json
        from tools.route_label_preview import pairs
        from tools.field_memory import templates
        from tools.route_label_review import SLOTS,SECONDS
        report = json.loads((self.data/'report.json').read_text())
        coverage = report['coverage']
        self.assertEqual(coverage['samples'],5130)
        self.assertEqual(coverage['map']['with_label']-coverage['plain']['with_label'],
                         coverage['gained']-coverage['lost'])
        self.assertGreater(coverage['map']['with_label'],.90*coverage['samples'])
        templates()
        for slot in SLOTS:
            row = report[slot]
            self.assertTrue(row['crc'])
            self.assertEqual(len(row['timers']),2)
            self.assertEqual(len(row['lap_inputs']),2)
            self.assertEqual(row['memory']['samples'],4*SECONDS)
            self.assertEqual(row['memory']['unknown'],0)
            if slot=='control':
                continue
            stats = row['display']
            frames = json.loads((self.data/f'{slot}-frames.json').read_text())
            self.assertEqual(stats['frames'],len(frames))
            self.assertEqual(stats['labels'],sum(bool(r[-1]) for r in frames))
            self.assertEqual(stats['partial'],[])
            self.assertTrue(all(r[5]==sum(g[3] for g in r[-1]) for r in frames))
        matched = list(pairs(self.data))
        self.assertGreater(len(matched),100)
        self.assertGreater(sum(bool(m[2][1]) for m in matched),sum(bool(m[1][1]) for m in matched))

    def test_pause_overlay(self):
        from tools.route_label_review import label_pixels
        with Image.open(self.data/'before-pause.png') as before, Image.open(self.data/'map-120.png') as after:
            self.assertGreater(label_pixels(before,None,{})[0],0)
            self.assertEqual(label_pixels(after,None,{})[0],0)
