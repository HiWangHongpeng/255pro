import tempfile
import unittest
from pathlib import Path
import xml.etree.ElementTree as ET
import numpy as np
from maps import clip, compile_map, pack, unpack, simplify, tracks, roads
from terrain import contours


class MapTests(unittest.TestCase):
    def test_seam(self):
        a, b = (-4, 0), (132, 64)
        self.assertEqual(clip(a, b, 0, 0), [0, 2, 64, 32])
        self.assertEqual(clip(a, b, 64, 0), [0, 32, 64, 62])
        self.assertIsNone(clip((2, -1), (8, -1), 0, 0))

    def test_codec(self):
        for k in range(4):
            coords = [64, 0, 32, 63]
            self.assertEqual(unpack(pack(k, coords)), (k, coords))

    def test_contour_orientation(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'grid.npz'
            np.savez(path, z=[[30, 30], [0, 0]], bounds=[100, 20, 101, 23])
            lines = list(contours(path, 10))
            self.assertTrue(any(all(abs(p[1]-22)<1e-6 for p in line) for line in lines))

    def test_simplification(self):
        self.assertEqual(simplify([(0, 0), (1, 0), (2, 0), (2, 3)]),
                         [(0, 0), (2, 0), (2, 3)])

    def test_gaps(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'input.xml'
            seg = '<trkseg><trkpt lon="1" lat="1"/><trkpt lon="2" lat="2"/></trkseg>'
            path.write_text('<gpx><trk>'+seg*2+'</trk></gpx>')
            self.assertEqual(len(list(tracks(path))), 2)
            path.write_text('<osm><node id="1" lon="1" lat="1"/><way><nd ref="1"/>'
                            '<nd ref="2"/><nd ref="1"/><tag k="highway" v="path"/></way></osm>')
            self.assertEqual([len(line) for _, line in roads(path)], [1, 1])

    def test_demo(self):
        params, tiles = compile_map('demo/route.gpx','build/demo.npz','demo/roads.osm',20,8)
        self.assertEqual(params[:2], (120, 30))
        self.assertEqual(len(tiles), 16)
        self.assertEqual({w>>28 for tile in tiles.values() for w in tile}, set(range(4)))
        for tile in tiles.values():
            for word in tile:
                self.assertTrue(all(0<=x<=64 for x in unpack(word)[1]))

    def test_extent(self):
        with self.assertRaisesRegex(ValueError, '超出'):
            compile_map('demo/route.gpx','build/demo.npz','demo/roads.osm',20,1)

    def test_manifest(self):
        for name in ['app','field']:
            root = ET.parse(name+'.xml')
            self.assertEqual(root.find('.//{*}product').get('id'), 'fr255')
        ET.parse('resources/resources.xml')

    def test_hgt(self):
        from hgt import crop
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'S01W002.hgt'
            grid = np.zeros((1201, 1201), dtype='>i2')
            grid[0, 0:2] = (1234, -32768)
            grid.tofile(path)
            z, bounds = crop(path, (-2, -.01, -1.99, 0))
            self.assertEqual(bounds[0], -2)
            self.assertEqual(z[0, 0], 1234)
            self.assertTrue(np.isnan(z[0, 1]))
            with self.assertRaises(ValueError):
                crop(path, (-2, -.01, -1.99, .01))

    def test_real_tolerance(self):
        for invalid in (-1, float('nan'), float('inf')):
            with self.assertRaisesRegex(ValueError, '容差'):
                compile_map('demo/route.gpx','build/demo.npz','demo/roads.osm',20,8,invalid)

    def test_bilinear(self):
        from tools.check_elevation import interpolate
        z = np.array([[10, 20], [20, 30]])
        self.assertAlmostEqual(17.5, interpolate(z, np.array([.25]), np.array([.5]))[0])
        with self.assertRaises(ValueError):
            interpolate(z, np.array([-.1]), np.array([0]))

    def test_negative_cells_and_boundary(self):
        from maps import cells
        self.assertEqual(set(cells((-64,1),(-64,2))), {(-2,0),(-1,0)})
        self.assertEqual(clip((-99,1),(-37,1),-128,0), [29,1,64,1])
        self.assertEqual(clip((-99,1),(-37,1),-64,0), [0,1,27,1])

    def test_corridor_outside_old_extent(self):
        params, tiles = compile_map('demo/route.gpx','build/demo.npz','demo/roads.osm',20,4,1,250)
        self.assertGreater(len(tiles),16)
        self.assertLess(min(y for _,y in tiles),0)
        lon,lat,sx,sy = params
        for x,y in next(tracks('demo/route.gpx')):
            for u in (-62.5,62.5):
                for v in (-62.5,62.5):
                    self.assertIn(((128+(x-lon)*sx+u)//64,(128+(lat-y)*sy+v)//64),tiles)
        with self.assertRaisesRegex(ValueError, 'DEM'):
            compile_map('demo/route.gpx','build/demo.npz','demo/roads.osm',20,4,1,1000)

    def test_raster_seam(self):
        from maps import raster
        tiles = {(-1,0): [pack(3,[50,30,64,30])], (0,0): [pack(3,[0,30,14,30])]}
        a,b = raster(tiles,-1,0), raster(tiles,0,0)
        self.assertEqual(a.getpixel((63,30)), (0,255,255))
        self.assertEqual(b.getpixel((0,30)), (0,255,255))
