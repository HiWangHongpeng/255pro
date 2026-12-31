import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from tools.activity_fit import distance_m, recording_seconds
from tools.recording_trial import generate, phases
from tools.replay_gaps import playback


def record(t,position=True,hr=125):
    return SimpleNamespace(timestamp=t*1000,position_lat=0,position_long=0 if position else None,
                           heart_rate=hr)


class Recording(unittest.TestCase):
    def test_missing_or_partial_records(self):
        rows = [record(0),record(1),record(3,False),record(4,True,0),record(5)]
        result = recording_seconds(rows,[(0,5000)])
        self.assertEqual(result,dict(interior_s=4,recorded_s=3,missing_record_s=1,
                         recorded_without_position_s=1,recorded_without_hr_s=1,
                         duplicate_records=0,boundary_records=2,outside_records=0))

    def test_pause_and_duplicates(self):
        rows = [record(1),record(2,False),record(2,True,None),record(4),
                record(6),record(10),record(11),record(13),record(14)]
        result = recording_seconds(rows,[(1000,4000),(10000,13000)])
        self.assertEqual(result,dict(interior_s=4,recorded_s=2,missing_record_s=2,
                         recorded_without_position_s=0,recorded_without_hr_s=0,
                         duplicate_records=1,boundary_records=4,outside_records=2))

    def test_edges_and_empty(self):
        empty = recording_seconds([],[(0,36000000)])
        self.assertEqual(empty['missing_record_s'],35999)
        short = recording_seconds([record(1)],[(0,1000),(1000,2000)])
        self.assertEqual(short['interior_s'],0)
        self.assertEqual(short['boundary_records'],1)
        for rows,windows in [([record(1.5)],[(0,2000)]),([],[(0,1999)]),
                             ([record(2),record(1)],[(0,3000)])]:
            with self.assertRaises(ValueError):
                recording_seconds(rows,windows)

    def test_constant_speed(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'turns.gpx'
            digest = generate(path)
            route = playback(path)
        self.assertEqual(len(route),145)
        self.assertEqual(digest,'0c4590b13cf5aec45a7167e656404760b52621f3572468d3aac992d9367e2193')
        self.assertLess(max(abs(distance_m(a,b)-2) for a,b in zip(route,route[1:])),.001)
        self.assertAlmostEqual(distance_m(route[8],route[40]),64,places=2)
        self.assertAlmostEqual(distance_m(route[40],route[72]),64/2**.5,places=2)

    def test_phase_boundaries_and_ambiguity(self):
        indices = [None,7,8,9,9,39,40,41,72,100,104,105,136,141]
        runs = phases(list(enumerate(indices)))
        self.assertEqual([row['source_indices'] for row in runs],[[9,39],[41],[100],[105]])
        with self.assertRaises(ValueError):
            phases([(1,12),(2,9)])

    def test_replay_archive(self):
        from bundle import digest
        from tools.recording_trial import callback_stats, GPX_SHA
        folder = Path('docs/measurements/recording-trial')
        report = json.loads((folder/'stats.json').read_text())
        log = folder/'profile.csv'
        self.assertEqual(digest(log),report['profile_sha256'])
        self.assertEqual(callback_stats(log.read_text()),report['profile'])
        self.assertEqual(report['gpx_sha256'],GPX_SHA)
        previous = json.loads(Path('docs/measurements/dense-probe/stats.json').read_text())
        self.assertNotEqual(report['probe']['decoded']['sha256'],report['control']['decoded']['sha256'])
        self.assertTrue(report['same_fix_times_and_indices'])
        self.assertEqual(report['probe']['fixes'],report['control']['fixes'])
        self.assertAlmostEqual(report['input_length_m'],288,places=2)
        for name in ('probe','control'):
            run = report[name]
            self.assertEqual(run['distinct_points'],{'straight':7,'turns':32})
            self.assertEqual(run['program_sha256'],previous[name+'_sha256'])
            self.assertEqual(phases(run['fixes']),run['phases'])
            for kind,total in run['distinct_points'].items():
                self.assertEqual(total,sum(len(p['source_indices']) for p in run['phases']
                                           if p['kind']==kind))
            self.assertEqual(run['timer_gps'],len(run['fixes']))
            seconds = run['recording_seconds']
            self.assertEqual(seconds['recorded_s']+seconds['missing_record_s'],seconds['interior_s'])
            self.assertEqual(seconds['recorded_s']+seconds['duplicate_records']+
                             seconds['boundary_records']+seconds['outside_records'],run['decoded']['records'])
