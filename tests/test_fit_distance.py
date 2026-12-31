from types import SimpleNamespace
from unittest import TestCase

from tools.fit_distance import aligned


def point(t,d,lon=116):
    return SimpleNamespace(timestamp=t*1000,distance=d,position_lat=40,position_long=lon)


class SameIntervals(TestCase):
    def test_short_pairs(self):
        rows=[point(1,20),point(6,30,116.0001),point(7,30,116.0001)]
        self.assertEqual(aligned(rows,[(0,8000)]),
            dict(gps_m=8.52,fit_m=10,seconds=6,pairs=2,total_s=8,skipped={}))

    def test_skips_missing_and_resets(self):
        rows=[point(0,0),point(1,1),point(2,None),point(3,3),point(4,4,None),
              point(5,5),point(6,0),point(7,2),point(13,10)]
        d=aligned(rows,[(0,13000)])
        self.assertEqual(d['skipped'],dict(missing=4,decrease=1,gap=1))
        self.assertEqual((d['pairs'],d['seconds'],d['fit_m']),(2,2,3))

    def test_no_bridge_across_pause_or_duplicate(self):
        rows=[point(t,t) for t in (0,1,1,2,3,4,6,7)]
        d=aligned(rows,[(0,2000),(6000,7000)])
        self.assertEqual(d['skipped'],dict(duplicate=3,pause=1))
        self.assertEqual((d['pairs'],d['seconds'],d['total_s'],d['fit_m']),(1,1,3,1))

    def test_no_valid_pair(self):
        d=aligned([point(0,0),point(1,None)],[(0,5000)])
        self.assertIsNone(d['gps_m'])
        self.assertIsNone(d['fit_m'])
        self.assertEqual(d['seconds'],0)
        with self.assertRaises(ValueError):
            aligned([point(1,0),point(0,1)],[(0,5000)])
        with self.assertRaises(ValueError):
            aligned([point(0,0),point(1,1,181)],[(0,5000)])
