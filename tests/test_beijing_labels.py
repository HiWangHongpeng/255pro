import unittest
from unittest.mock import patch

import numpy as np

from tools.beijing import Grid, WEST, NORTH
from tools.beijing_labels import annotate,elevations,glyph
from tools.beijing_label_review import verify_tile
from tools.label_review import visible


class BeijingLabels(unittest.TestCase):
    def setUp(self):
        self.grid = Grid(4)
        self.area = [WEST,NORTH-1,WEST+1,NORTH]
        self.tile = np.zeros((128,128),dtype=np.uint8)
        self.tile[64,:] = 8
        self.z = np.full((2,2),1100.)

    def render(self):
        return annotate(self.tile,self.z,self.area,self.grid,0,{})

    def test_number_and_connector(self):
        out,rows = self.render()
        self.assertEqual(len(rows),1)
        _,x,y,h,l,t,err = rows[0]
        self.assertEqual((x,y,h,err),(64,64,1100,0))
        self.assertEqual(verify_tile(self.tile,out,rows,np.full_like(self.tile,11)),glyph(h).sum()+3)
        self.assertTrue(np.array_equal(out[t:t+10,l:l+30]==8,glyph(h)))
        self.assertTrue(np.array_equal(out[64],self.tile[64]))
        self.assertEqual(glyph(900).shape,(10,22))

    def test_protected_pixels_and_dense_map(self):
        for color in (2,3,4,5,6,7,8):
            self.tile.fill(color)
            self.tile[64,:] = 8
            out,rows = self.render()
            self.assertEqual(rows,[])
            self.assertTrue(np.array_equal(self.tile,out))

    def test_park_and_edge(self):
        self.tile.fill(1)
        self.tile[:,0] = 8
        out,rows = self.render()
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0][1],0)
        self.assertTrue((out[:,-10:]==1).all())

    def test_spacing_across_tiles(self):
        self.tile.fill(0)
        self.tile[:,0] = 8
        _,rows = annotate(self.tile,self.z,self.area,self.grid,1,{(5,0):[(767,64)]})
        self.assertFalse(rows)

    def test_inconsistent_height(self):
        for height in (0, 1060, 1093.999, np.nan):
            self.z.fill(height)
            _,rows = self.render()
            self.assertFalse(rows)
        self.z.fill(1094)
        _,rows = self.render()
        self.assertEqual(rows[0][-1],6)

    def test_bilinear_no_extrapolation(self):
        z = np.array([[0.,100.],[200.,300.]])
        x = np.array([.5,-.1,.5])*self.grid.sx
        y = np.array([.5,.5,1.1])*self.grid.sy
        samples = elevations(z,self.area,self.grid,x,y)
        self.assertAlmostEqual(samples[0],150)
        self.assertTrue(np.isnan(samples[1:]).all())

    def test_review_rejects_corruption(self):
        out,rows = self.render()
        with self.assertRaises(ValueError):
            verify_tile(self.tile,out,rows,np.full_like(self.tile,10))
        for y,x in [(64,64),(12,12)]:
            changed = out.copy()
            changed[y,x] = 8 if not self.tile[y,x] else 0
            with self.assertRaises(ValueError):
                verify_tile(self.tile,changed,rows,np.full_like(self.tile,11))

    def test_complete_digits_on_screen(self):
        frame = np.zeros((260,260,3),dtype=np.uint8)
        mask = glyph(900)
        labels = [(30,60,900,mask)]
        frame[60:70,30:52][mask] = [255,170,85]
        self.assertEqual(visible(frame,(130,130),labels),[900])
        self.assertFalse(visible(frame,(161,130),labels))
        frame[60,30] = 0
        self.assertFalse(visible(frame,(130,130),labels))

    def test_labels_mode_uses_cached_base(self):
        from tools.beijing_build import build,OUTPUTS,CACHE
        with patch('tools.beijing_labels.generate') as add, patch('tools.beijing_build.generate') as base, \
                patch('pathlib.Path.exists',side_effect=[False,True]):
            build('labels')
        base.assert_not_called()
        add.assert_called_once_with(OUTPUTS['relief'],CACHE,OUTPUTS['labels'])

    def test_distance_windows(self):
        from tools.label_visibility import inside,summary
        self.assertFalse(inside(-1,-1,22))
        self.assertFalse(inside(100,30,30))
        self.assertTrue(inside(-60,20,30))
        self.assertEqual(summary([0,10,20,30],[set(),set(),{1,2},{2}]),
                         dict(distinct=2,with_label=2,counts={0:2,1:1,2:1},longest_unlabelled_m=[0,10]))

    def test_review_totals(self):
        from bundle import PROJECT
        from tools.label_trial import read
        folder = PROJECT/'docs/measurements/beijing/labels'
        data = read(folder/'check.json')
        info = read(folder/'grid.json')
        source = read(folder.parent/'relief/city/report.json')
        self.assertEqual(data['count'],sum(data['heights'].values()))
        self.assertEqual(data['count'],info['labels']['count'])
        self.assertEqual(data['index'],info['labels']['index'])
        self.assertEqual(data['base'],source['resource_sha256'])
        self.assertEqual(data['resource'],info['resource_sha256'])
        self.assertEqual(source['tiles'],info['tiles'])
        self.assertEqual(data['pixels'],sum(info['pixels'].values()))
        self.assertEqual(data['added'],info['pixels']['8']-source['pixels']['8'])
        for color in '234567':
            self.assertEqual(info['pixels'][color],source['pixels'][color])
        coverage = read(folder/'visibility.json')
        for layer in ('base','route','either'):
            group = coverage[layer]
            self.assertEqual(sum(group['counts'].values()),coverage['samples'])
            self.assertEqual(group['with_label']+group['counts']['0'],coverage['samples'])

    def test_preview_near_edge(self):
        from tools.beijing_viewer import preview_keys
        keys = preview_keys(self.grid,[('西北',WEST,NORTH)],[])
        self.assertEqual(keys,{0,1,self.grid.cols,self.grid.cols+1})
