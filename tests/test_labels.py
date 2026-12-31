import tempfile
import unittest
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np

from maps import Tiles, choose_labels, pack
from terrain import contour_levels
from tools.pace_gpx import generate


class Labels(unittest.TestCase):
    def test_signed_levels(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'grid.npz'
            np.savez(path,z=[[75,75],[-75,-75]],bounds=[100,20,101,23])
            lines = list(contour_levels(path,40))
            self.assertEqual([z for z,_ in lines],[-40,0,40])
            for z,line in lines:
                for _,lat in line:
                    self.assertAlmostEqual((lat-21.5)*50,z)

    def test_avoid_roads_route_and_neighbours(self):
        for layer in (1,2,3):
            tiles = Tiles({(0,0):[pack(layer,[0,14,64,14])],(1,0):[],(2,0):[]})
            choose_labels(tiles,{(0,0):[(2,32,14,0),(1,32,40,-40)],
                                 (1,0):[(1,33,42,40)],(2,0):[(1,32,40,80)]})
            self.assertEqual(tiles.labels,{(0,0):(32,40,-40),(2,0):(32,40,80)})

    def test_pace(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            route = root/'route.gpx'
            route.write_text('<gpx/>')
            with self.assertRaises(ValueError):
                generate(root)
            route.write_text('<gpx>'+''.join(
                f'<trkpt lat="0" lon="{i/3000}"><ele>10</ele></trkpt>'
                for i in range(1717))+'</gpx>')
            samples = generate(root)
            self.assertEqual(len(samples),451)
            np.testing.assert_allclose(np.diff(samples[:,0])*111320,3)
            times = ET.parse(root/'pace.gpx').findall('.//{*}time')
            self.assertEqual(times[-1].text,'2025-01-01T00:07:30Z')
            longer = generate(root,mile=True)
            self.assertEqual(len(longer),401)
            np.testing.assert_allclose(np.diff(longer[:,0])*111320,5)
            self.assertTrue((root/'mile.gpx').exists())


class Replay(unittest.TestCase):
    def test_match_by_elapsed_time(self):
        from tools.activity_fit import replay_stats
        route = [(0,i/1000) for i in range(20)]
        fixes = [(1000*i+100,*route[i]) for i in (0,1,12,13)]
        result = replay_stats(fixes+[(22000,0,0)],100,route)
        self.assertEqual(result['max_m'],0)
        self.assertEqual(result['outside'],1)
        self.assertEqual(replay_stats([(100,1,1)]+fixes,100,route)['over_30m'],1)
        with self.assertRaises(ValueError):
            replay_stats([],100,route)

    def test_endpoints(self):
        from tools.activity_fit import distance_m, reference_points
        self.assertAlmostEqual(distance_m((0,0),(0,.001)),111.195,places=2)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'markers.gpx'
            path.write_text('<gpx><trkseg><trkpt lat="0" lon="0"/><trkpt lat="0" lon=".1"/></trkseg></gpx>')
            self.assertEqual(reference_points(path),[(0,0),(0,.1)])
            path.write_text(path.read_text().replace('.1','nan'))
            with self.assertRaises(ValueError):
                reference_points(path)


class LabelCheck(unittest.TestCase):
    def test_encoded_height(self):
        from tools.check_corridor import label_stats
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'grid.npz'
            np.savez(path,z=[[0,0],[-80,-80]],bounds=[-2,-2,2,2])
            params = dict(LON=0,LAT=0,SX=100,SY=100)
            # 第 1 行、第 -1 列的锚点在纬度 0.32 度，DEM 插值为 -33.6 米。
            result = label_stats(params,{9999:((500-40)<<12)|(32<<6)|32},path)
            self.assertEqual(result,dict(p95_m=6.4,max_m=6.4))
