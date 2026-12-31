import json
import math
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from tools.course_check import assess,check,stations


def xy(x,y=0):
    return math.degrees(y/6371000),math.degrees(x/6371000)


class Courses(TestCase):
    ring = [xy(0),xy(250),xy(250,250),xy(0,250),xy(0)]

    def test_same_endpoints_not_enough(self):
        result = assess(self.ring,list(enumerate([xy(0)]*10)))
        self.assertEqual((result['first_m'],result['last_m']),(0,0))
        self.assertTrue(result['endpoint_zones_overlap'])
        self.assertTrue(result['issues'])
        self.assertEqual(result['matched_prefix'],1)
        self.assertAlmostEqual(result['first_missing_m'],250,places=1)

    def test_ring_order_and_same_second(self):
        good = assess(self.ring,list(enumerate(self.ring)))
        self.assertFalse(good['issues'])
        self.assertEqual(good['matched_prefix'],5)
        reverse = assess(self.ring,list(enumerate(reversed(self.ring))))
        self.assertTrue(reverse['issues'])
        duplicate_time = assess(self.ring,list(zip([0,1,1,2,3],self.ring)))
        self.assertEqual(duplicate_time['matched_prefix'],2)

    def test_first_last_must_be_actual_samples(self):
        for positions in [[xy(100),*self.ring],[*self.ring,xy(100)]]:
            self.assertTrue(assess(self.ring,list(enumerate(positions)))['issues'])

    def test_sparse_route_and_repeated_vertex(self):
        route = [xy(0),xy(1000),xy(1000),xy(50010)]
        _,points = stations(route)
        self.assertEqual(len(points),202)
        result = assess(route,list(enumerate(points)))
        self.assertFalse(result['issues'])
        self.assertEqual(result['route_m'],50010)
        self.assertAlmostEqual(result['spacing_m'],248.81,places=2)

    def test_tight_loops_require_manual_review(self):
        route = [xy(0),xy(10),xy(0)]*20
        self.assertTrue(assess(route,list(enumerate(route)))['issues'])
        with self.assertRaises(ValueError):
            stations([xy(0),xy(5)])

    @patch('tools.course_check.reference_points')
    @patch('tools.course_check.read_activity')
    def test_dont_use_positions_during_pause(self,read,gpx):
        gpx.return_value = self.ring
        data = [SimpleNamespace(name='record',timestamp=t*1000,position_lat=a,position_long=b)
                for t,(a,b) in enumerate(self.ring)]
        read.return_value = (0,data,[],[(0,1000),(3000,4000)])
        result = check(Path('course.gpx'),Path('activity.fit'))
        self.assertEqual(result['positions'],4)
        self.assertEqual(result['matched_prefix'],2)
        self.assertTrue(result['issues'])

    def test_hk_loop_reference_and_counterexamples(self):
        runs = json.loads(Path('docs/measurements/arrival/course.json').read_text())['results']
        for tag,count in [('full_fit',208),('reverse',3),('missing',87)]:
            case = runs[tag]
            self.assertTrue(case['endpoint_zones_overlap'])
            self.assertEqual(case['stations'],208)
            self.assertEqual(case['matched_prefix'],count)
            self.assertEqual(bool(case['issues']),tag!='full_fit')

    def test_hidden_out_and_back(self):
        line = [xy(x) for x in range(0,531,5)]
        route = line+[line[-1]]*5+line[-2:-22:-1]+line[-20:]
        parked = list(enumerate(line+[line[-1]]*45))
        self.assertFalse(assess(route,parked)['issues'])
        report = assess(route,parked,bends=True)
        self.assertEqual(report['added_stations_m'],[530,630])
        self.assertEqual(report['first_missing_m'],630)
        full = assess(route,list(enumerate(route)),bends=True)
        self.assertFalse(full['issues'])
        self.assertEqual(full['stations'],6)
        self.assertEqual(full['matched'][-2]['course_m'],630)

    def test_regular_stations_retained_across_date_line(self):
        route = [(0,179.998),(0,-179.998),(0,-179.998),(0,179.998)]
        _,points = stations(route)
        result = assess(route,list(enumerate(points)),bends=True)
        self.assertFalse(result['issues'])
        self.assertFalse(result['added_stations_m'])
        self.assertTrue(all(abs(lon)>179 for _,lon in points))

    def test_bend_at_short_diagonal(self):
        route = [xy(0),xy(100),xy(100,100),xy(200,100)]
        shortcut = [xy(0),xy(100,50),xy(200,100)]
        self.assertFalse(assess(route,list(enumerate(shortcut)))['issues'])
        full = assess(route,list(enumerate(route[:2]+[shortcut[1]]+route[2:])),bends=True)
        self.assertEqual(full['added_stations_m'],[100,200])
        self.assertFalse(full['issues'])
        self.assertEqual(assess(route,list(enumerate(shortcut)),bends=True)['first_missing_m'],100)
