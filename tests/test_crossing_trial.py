import json
from pathlib import Path
import unittest

import numpy as np

from tools.crossing_trial import (KEEP, X, Y, NAMES, identify, layers, match_fixes,
                                  runs, seams, summarize)


class Crossing(unittest.TestCase):
    def test_return_to_cell(self):
        cells = np.array([[1,-1],[1,-1],[0,1],[0,1],[0,1],[1,-1],[1,-1]])
        self.assertEqual(runs(cells).tolist(),[0,3,6])
        self.assertEqual(runs(-cells).tolist(),[0,3,6])

    def test_palette(self):
        rgb = np.array([[[0,255,255],[170,85,0],[0,255,0],[255,255,255],
                         [255,0,0],[255,170,85],[0,0,0]]])
        self.assertEqual(layers(rgb).tolist(),[[1,2,3,4,0,0,0]])

    def test_ambiguous_and_missing(self):
        image = np.array([[1,1],[2,2]],dtype=np.uint8)
        masks = np.array([image,3-image])
        sizes = np.array([4,4])
        self.assertEqual(identify(image,masks,sizes),(0,1.,1.))
        self.assertIsNone(identify(image,np.array([image,image]),sizes)[0])
        self.assertIsNone(identify(np.zeros_like(image),masks,sizes)[0])
        self.assertIsNone(identify(np.array([[1,1],[0,0]]),masks,sizes)[0])

    def test_edges(self):
        ref = np.zeros(KEEP.shape,dtype=np.uint8)
        # 中心对应地图 (-64,-64)。左右、上下、斜向和非跨界的四条短线。
        for x,y,c in [(-1,-20,1),(0,-20,1),(-10,-1,2),(-10,0,2),
                      (63,-21,3),(64,-22,3),(35,4,4),(36,4,4)]:
            ref[(X==x)&(Y==y)] = c
        shot = ref.copy()
        shot[(X==-10)&(Y==0)] = 0
        shot[ref==3] = 0
        self.assertEqual(seams([-64,-64],ref,shot),[[0,0,1],[0,1,0],[1,0,0],[0,0,0]])

    def test_unique_fix(self):
        points = [(22,114),(22,114.01),(22,114.010001)]
        self.assertEqual(match_fixes(points,[points[0],points[0],points[2],(22,116)]),({0},2))

    def test_missing_and_backtrack(self):
        def frame(i,red=True):
            return dict(frame=0,ms=0,red=red,index=i,score=1.,
                        colors={n:[10,25,10] for n in NAMES},edges=[[0,0,1]]*4)
        frames = [frame(0),frame(0),frame(1,False),frame(None),frame(2),frame(3),frame(2)]
        data = summarize([dict(cell=[i,i]) for i in range(5)],frames,{0,1,2})
        self.assertEqual(data['backwards'],[[3,2]])
        self.assertEqual(data['steps'],1)
        self.assertEqual(data['unrecognized'],1)
        self.assertEqual(data['only_screen'],[3])
        self.assertEqual(data['only_fit'],[1])
        self.assertEqual(data['neither'],[4])
        self.assertEqual(data['colors']['trail']['weak'],[0,2,3])
        self.assertEqual(data['edges'],[0,0,12])
        self.assertIsNone(data['points'][1]['frame'])

    def test_recorded(self):
        from PIL import Image
        from tools.crossing_trial import seams
        root = Path('docs/measurements/crossing')
        data = json.loads((root/'report.json').read_text())
        old = json.loads((root.parent/'return-guard/report.json').read_text())
        self.assertEqual(data['program'],old['runs']['return-new']['program'])
        self.assertTrue(data['fit']['crc'] and data['fit']['decoded']['timing_agrees'])
        self.assertEqual(data['frames'],984)
        self.assertEqual((data['memory']['samples'],data['memory']['unknown']),(984,0))
        analysis = data['analysis']
        points = analysis['points']
        self.assertEqual(len(points),237)
        self.assertEqual(len({tuple(p['cell']) for p in points}),214)
        self.assertTrue(all(a['cell']!=b['cell'] and a['point']<b['point']
                            for a,b in zip(points,points[1:])))
        hits = {i for i,p in enumerate(points) if p['frame'] is not None}
        recorded = {i for i,p in enumerate(points) if p['fit']}
        self.assertEqual(analysis['only_screen'],sorted(hits-recorded))
        self.assertEqual(analysis['only_fit'],sorted(recorded-hits))
        self.assertEqual(analysis['neither'],sorted(set(range(237))-hits-recorded))
        self.assertEqual((analysis['screen'],analysis['fit']),(len(hits),len(recorded)))
        self.assertFalse(analysis['backwards'])
        self.assertEqual(analysis['steps'],sum(i+1 in hits for i in hits))
        self.assertEqual(analysis['edges'],np.sum([x['edges'] for x in analysis['colors'].values()],axis=0).tolist())
        views = list(root.glob('view-*.png'))
        self.assertGreaterEqual(len(views),3)
        for path in views:
            i = int(path.stem.split('-')[1])
            image = np.asarray(Image.open(path))
            self.assertEqual(image.shape,(260,260,3))
            self.assertTrue(np.all(image[128:133,128:133]==[255,0,0]))
            actual = layers(image[130+Y,130+X])*KEEP
            expected = layers(np.asarray(Image.open(root/f'ref-{i}.png')))
            masks = np.array([expected,np.zeros_like(expected)])
            match,score,_ = identify(actual,masks,(masks!=0).sum(axis=(1,2)))
            self.assertEqual((match,score),(0,points[i]['score']))
            self.assertGreater(np.sum(seams(points[i]['center'],expected,actual)),0)

    def test_integer_boundary(self):
        from tools.crossing_trial import semicircles
        lon = 114.31731
        saved = semicircles([lon])[0]
        self.assertEqual(saved,114.3173099309206)
        def origin(x):
            return int(2-(x-114.33068)*25729.15166171812)
        self.assertEqual((origin(lon),origin(saved)),(345,346))
        data = json.loads(Path('docs/measurements/crossing/report.json').read_text())
        points = data['analysis']['points']
        self.assertEqual([i for i,p in enumerate(points) if p['source_center']!=p['center']],[229])
        self.assertEqual(data['fit']['semicircle_matches'],237)
        self.assertEqual(points[229]['score'],1.)
        self.assertEqual((data['analysis']['screen'],data['analysis']['steps']),(219,200))
        self.assertEqual(len(data['fit']['decoded']['actions']['distance']),30)
        self.assertEqual(data['fit']['decoded']['laps'],31)
        self.assertEqual(data['memory']['max_displayed_kB'],121.3)
