import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase

from tools.distance_trial import (
    BLOCK, CASES, DURATION, LATITUDES, STEP_M, compare, cumulative,
    directional, generate, paired, playback)
from tools.fit_crosscheck import check_timing


class DistanceTests(TestCase):
    def test_dual_decoding(self):
        raw = dict(timestamp=1,position_lat=2**29,position_long=-(2**30),distance=16.31)
        msg = SimpleNamespace(name='record',timestamp=631065601000,position_lat=45.0,
                              position_long=-90.0,distance=16.31)
        check_timing({'record_mesgs':[raw]},[msg])
        for key in ('position_lat','position_long','distance'):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError,key):
                check_timing({'record_mesgs':[{**raw,key:raw[key]+1}]},[msg])
        session = SimpleNamespace(name='session',timestamp=631065601000,total_distance=16.31)
        with self.assertRaisesRegex(ValueError,'total_distance'):
            check_timing({'session_mesgs':[dict(timestamp=1,total_distance=16.3)]},[session])

    def test_fixed_distance(self):
        with TemporaryDirectory() as tmp:
            for name,lat in LATITUDES.items():
                with self.subTest(name=name):
                    path = Path(tmp)/'case.gpx'
                    generate(path,lat)
                    models = cumulative(playback(path))
                    distances = models['sphere_m']
                    self.assertEqual(len(distances),DURATION+1)
                    for a,b in zip(distances,distances[1:]):
                        self.assertAlmostEqual(b-a,STEP_M,places=4)
                    self.assertLess(abs(distances[-1]-models['projected_m'][-1]),.4)
                    rows = directional(list(enumerate(models['equal_angle_m'])),models)
                    for row in rows.values():
                        self.assertEqual(row['observations'],BLOCK+1)
                        self.assertAlmostEqual(row['sphere_m'],BLOCK*STEP_M)
                    scale = 111320/math.radians(1)/6371000
                    self.assertAlmostEqual(rows['north']['fit_to_sphere'],scale,places=4)
                    self.assertAlmostEqual(rows['east']['fit_to_sphere'],
                                           scale/math.cos(math.radians(lat)),places=4)

    def test_interval_comparison(self):
        models = {'sphere_m':[0,10,20,30,40,50]}
        result = compare([(1,12),(3,33),(4,42)],models)
        self.assertEqual(result['max_abs_error_m']['sphere_m'],1)
        self.assertEqual(result['fit_m'],30)
        self.assertEqual(result['sphere_m'],30)
        for end in ((1,15),(2,11),(None,15),(2,None),(2,float('nan')),(6,15)):
            with self.subTest(end=end),self.assertRaises(ValueError):
                compare([(1,12),end],models)
        with self.assertRaises(ValueError):
            compare([(1,12)],models)

    def test_pair(self):
        a = [(1,3.1),(3,9.1),(5,15.2)]
        b = [(0,0),(1,3.2),(5,15.2)]
        self.assertEqual(paired(a,b),dict(common_points=2,field_only=[3],control_only=[0],
                                          max_distance_delta_m=.1))
        with self.assertRaises(ValueError):
            paired(a,b[:2])

    def test_archive(self):
        folder = Path('docs/measurements')
        report = json.loads((folder/'distance-trial.json').read_text())
        package = json.loads((folder/'dense-package.json').read_text())
        prior = json.loads((folder/'recording-trial/stats.json').read_text())
        self.assertEqual(report['programs']['field'],package['programs']['field.prg']['sha256'])
        self.assertEqual(report['programs']['control'],prior['control']['program_sha256'])
        hashes = set()
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'input.gpx'
            for name,source in CASES.items():
                self.assertEqual(generate(path,LATITUDES[source]),report['gpx'][source])
                models = cumulative(playback(path))
                run = report['runs'][name]
                self.assertEqual(run['directions'],directional(run['points'],models))
                for k,v in compare(run['points'],models).items():
                    self.assertEqual(run[k],v)
                hashes.add(run['decoded']['sha256'])
            from tools.recording_trial import generate as turns
            self.assertEqual(turns(path),prior['gpx_sha256'])
            models = cumulative(playback(path))
            for name,run in report['previous'].items():
                self.assertEqual(run['decoded'],prior[name]['decoded'])
                for k,v in compare(run['points'],models).items():
                    self.assertEqual(run[k],v)
                hashes.add(run['decoded']['sha256'])
        self.assertEqual(len(hashes),6)
        pair = paired(report['runs']['field']['points'],report['runs']['hk']['points'])
        self.assertEqual(pair,report['hk_pair'])
        self.assertEqual(pair['max_distance_delta_m'],0)
