import gzip
import tempfile
import unittest
from pathlib import Path

import numpy as np
from prepare import bounds_for, fetch, mosaic, tile_id


class PreparationTests(unittest.TestCase):
    def test_bounds(self):
        west,south,east,north = bounds_for([(114.3,22.4),(114.32,22.45)],250)
        self.assertLess(west,114.297)
        self.assertGreater(east,114.323)
        self.assertLess(south,22.397)
        self.assertGreater(north,22.453)
        for end in [(180,0),(114,91),(float('nan'),22)]:
            with self.assertRaises(ValueError):
                bounds_for([(114.3,22.4),end],250)

    def test_offline_missing_cache(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ValueError, '缓存'):
                fetch(Path(folder)/'tile', 'invalid', True)

    def test_four_tiles_around_origin(self):
        with tempfile.TemporaryDirectory() as folder:
            cache = Path(folder)
            self.assertEqual(tile_id(-1,-1),'S01W001')
            for x in [-1,0]:
                for y in [-1,0]:
                    field = np.full((1201,1201), 10*y+x, dtype='>i2')
                    with gzip.open(cache/(tile_id(x,y)+'.hgt.gz'),'wb') as f:
                        f.write(field.tobytes())
            z,box,files = mosaic((-.125,-.125,.125,.125),cache,True)
            self.assertEqual(len(files),4)
            self.assertEqual(z.shape,(301,301))
            self.assertEqual(box,[-.125,-.125,.125,.125])
            self.assertEqual(z[0,0],-1)
            self.assertEqual(z[-1,-1],-10)
            self.assertTrue(np.all(z[151:,:151]==-11))

    def test_package_isolation(self):
        from contextlib import chdir
        import json
        from unittest.mock import patch
        from prepare import prepare
        import subprocess
        with tempfile.TemporaryDirectory() as folder, chdir(folder):
            route = Path('sample.gpx')
            route.write_text('<gpx><trk><trkseg><trkpt lon=".2" lat=".2"/><trkpt lon=".21" lat=".2"/></trkseg></trk></gpx>')
            def cached_osm(path, *args):
                path.write_text('<osm/>')
            with patch('prepare.mosaic',return_value=(np.zeros((20,20)),[0,0,1,1],[])), patch('prepare.fetch',side_effect=cached_osm):
                first = prepare(route,250,True,False)
                report = json.loads((first/'report.json').read_text())
                self.assertAlmostEqual(report['distance_m'],1113.2,places=1)
                self.assertGreater(report['layers']['route'],0)
                self.assertFalse(report['programs'])
                self.assertTrue(report["elevation"]["low_relief"])
                self.assertEqual(report["elevation"]["climbs"],[])
                with patch('prepare.subprocess.run',side_effect=subprocess.CalledProcessError(1,'make')):
                    with self.assertRaises(subprocess.CalledProcessError):
                        prepare(route,250,True,True)
                self.assertEqual(list(Path('build/packages').iterdir()),[])
                self.assertTrue((first/'preview.png').is_file())
