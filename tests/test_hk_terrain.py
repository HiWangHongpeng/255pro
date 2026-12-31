import io
import json
import re
from pathlib import Path
import unittest

import numpy as np

from tools.hk_terrain import assess, reference, sample_ascii
from tools.terrain_report import render


def tile(rows='12 14 16\n6 8 10\n0 2 4\n'):
    return io.BytesIO(('ncols 3\nnrows 3\nxllcorner 10\nyllcorner 20\n'
                      'cellsize 2\nNODATA_value -9999\n'+rows).encode())


class TerrainCheck(unittest.TestCase):
    def test_centres_corners_and_unsorted_points(self):
        east = [11,15,11,15,12,12,13,15]
        north = [21,25,25,21,22,22,23,22]
        np.testing.assert_allclose(sample_ascii(tile(),east,north),[0,16,12,4,4,4,8,7])
        np.testing.assert_allclose(sample_ascii(tile(),[12],[22]),[4])
        with self.assertRaisesRegex(ValueError,'超出'):
            sample_ascii(tile(),[10.999],[21])

    def test_invalid_cell_contribution(self):
        rows = '12 14 16\n6 -9999 10\n0 2 4\n'
        self.assertEqual(sample_ascii(tile(rows),[11],[21])[0],0)
        with self.assertRaisesRegex(ValueError,'缺测'):
            sample_ascii(tile(rows),[12],[22])
        for text in ('12 14 16\n6 8 10\n','12 14 16\n6 8\n0 2 4\n',
                     '12 14 16\n6 8 10\n0 2 4\n1 2 3\n'):
            with self.assertRaises(ValueError):
                sample_ascii(tile(text),[12],[22])

    def test_monotone_profile_and_vertical_offset(self):
        for stride in (1,5):
            z = np.linspace(0,400,41*stride+1)
            np.testing.assert_allclose(reference(z,stride),[400,300,200,100])
            np.testing.assert_allclose(reference(z+112,stride),[400,300,200,100])
            np.testing.assert_allclose(reference(z[::-1],stride),[0]*4)

    def test_bad_grid_and_outside_limit(self):
        report = dict(gpx='a'*64,elevation=dict(quarter_remaining_m=[441,330,200,100],
                                              low_relief=False,sample_count=41))
        with self.assertRaisesRegex(ValueError,'采样数'):
            assess(report,np.arange(200),'test')
        with self.assertRaisesRegex(ValueError,'全部为零'):
            assess(report,np.zeros(201),'test')
        _,checks = assess(report,np.linspace(0,400,201),'test')
        self.assertFalse(checks['main']['within_all'])
        data = render({'<test>':dict(length_m=1000,**checks)})
        self.assertIn('&lt;test&gt;',data)
        self.assertIn('超差位置　0%',data)
        self.assertNotIn('<script',data)

    def test_archived_checks_and_package(self):
        folder = Path('docs/measurements/hk-terrain')
        data = json.loads((folder/'checks.json').read_text())
        package = json.loads((folder/'package.json').read_text())
        self.assertIn('本地安装包的报告',render({'本地':package}))
        self.assertNotIn('Skadi',render({'本地':package}))
        self.assertEqual(len(data),6)
        self.assertEqual(sum(d['samples'] for d in data.values()),13981)
        for mode in ('main','dense'):
            self.assertEqual(package[mode]['checks'],data['hk100-2027-56k'][mode]['checks'])
            for d in data.values():
                rows = d[mode]['checks']
                self.assertEqual([r['percent'] for r in rows],[0,25,50,75])
                for r in rows:
                    ref = r['reference_m']
                    self.assertEqual(r['within'],abs(r['estimate_m']-ref)<=max(30,ref*.1))
                self.assertTrue(d[mode]['within_all'])

    def test_simulator_matches_all_checkpoints(self):
        folder = Path('docs/measurements/hk-terrain')
        data = json.loads((folder/'checks.json').read_text())
        blocks = (folder/'simulator.txt').read_text().split('SAMPLE ')[1:]
        self.assertCountEqual([block.splitlines()[0] for block in blocks],data.keys())
        for block in blocks:
            item = data[block.splitlines()[0]]
            self.assertIn('PASSED (passed=1, failed=0, errors=0)',block)
            self.assertIn(f'HILLS n={item["hills"]} samples={item["samples"]}',block)
            values = re.findall(r'^QUARTER (\d+) UP (\d+)m ',block,re.M)
            self.assertEqual([(int(i)*25,int(m)) for i,m in values],
                             [(r['percent'],r['estimate_m']) for r in item['main']['checks']])
