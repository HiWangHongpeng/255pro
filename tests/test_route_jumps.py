import json
import math
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from tools.course_check import check
from tools.route_jump_trial import archive
from tools.route_jumps import CourseIndex,lower_bound,screen


def xy(x,y=0):
    return math.degrees(y/6371000),math.degrees(x/6371000)


class BranchChecks(TestCase):
    def setUp(self):
        self.route = [xy(0),xy(500),xy(500,34),xy(0,34)]
        self.index = CourseIndex(self.route)
        self.times = [(10000,45000)]

    def test_shortcut_vs_turn(self):
        fixes = [(0,xy(100)),(5,xy(100,34)),(6,xy(100))]
        report = screen(self.index,fixes,self.times)
        self.assertEqual(report['checked_pairs'],2)
        self.assertEqual(len(report['jumps']),2)
        self.assertTrue(all(790<r['min_course_m']<=834 for r in report['jumps']))
        bend = [xy(472),xy(500),xy(500,34),xy(472,34)]
        self.assertFalse(screen(self.index,list(enumerate(bend)),self.times)['jumps'])
        self.assertFalse(screen(self.index,[(0,xy(250)),(1,xy(200))],self.times)['jumps'])

    def test_never_choose_one_branch_at_crossing(self):
        self.assertEqual(lower_bound([5,50,900],[53,3000]),0)
        self.assertEqual(lower_bound([5,50,900],[200,3000]),146)
        loop = CourseIndex([xy(0),xy(0),xy(500),xy(500,6),xy(0,6),xy(0,6)])
        self.assertFalse(screen(loop,[(0,xy(100)),(1,xy(100,6))],self.times)['jumps'])
        cross = CourseIndex([xy(-300,0),xy(300,0),xy(0,-300),xy(0,300)])
        self.assertFalse(screen(cross,[(0,xy(-20)),(1,xy(0)),(2,xy(20))],self.times)['jumps'])

    def test_date_line_polar_and_zero_length(self):
        for lat in (0,86):
            end = 180-.01
            index = CourseIndex([(lat,end),(lat,end),(lat,-end)])
            self.assertTrue(index.candidates((lat,180)))
            self.assertEqual(index.candidates((lat,-180)),index.candidates((lat,180)))
        for route in ([xy(0),xy(0)],[xy(0),xy(1100000)]):
            with self.assertRaises(ValueError):
                CourseIndex(route)

    def test_irregular_samples(self):
        a,b = xy(100),xy(100,34)
        rows = [(0,a),(1,b),(1,b),(2,a),(3,b),(4,xy(100,100)),(20,a),(21,xy(250))]
        result = screen(self.index,rows,[(10000,12000),(13000,40000)])
        self.assertEqual(result['checked_pairs'],0)
        self.assertEqual(result['skipped'],dict(duplicate=3,pause=1,outside=1,time=1,far=1))
        with self.assertRaises(ValueError):
            screen(self.index,[(0,a),(1,b),(0,a)],self.times)
        with self.assertRaises(ValueError):
            screen(self.index,[(0,a),(2,b)],[(10000,11000),(13000,50000)])
        self.assertEqual(len(screen(self.index,[(0,a),(15,b)],self.times)['jumps']),1)

    def test_course_check_opt_in(self):
        records = [SimpleNamespace(name='record',timestamp=10000+i*1000,
                                   position_lat=lat,position_long=lon)
                   for i,(lat,lon) in enumerate([xy(100),xy(100,34)])]
        with patch('tools.course_check.read_activity',return_value=(0,records,[],self.times)), \
                patch('tools.course_check.reference_points',return_value=self.route):
            self.assertNotIn('branches',check('gpx','fit'))
            data = check('gpx','fit',branches=True)
            self.assertEqual(len(data['branches']['jumps']),1)
            self.assertIn('路线里程差',data['issues'][-1])

    def test_trial(self):
        data = json.loads(Path('docs/measurements/branches/report.json').read_text())
        samples = data['simulator']
        self.assertEqual(len(samples),15)
        self.assertEqual(dict(archive()),{k:v['sha256'] for k,v in samples.items()})
        for name,row in samples.items():
            d = row['branches']
            self.assertEqual(d['positions']-1,d['checked_pairs']+sum(d['skipped'].values()))
            expected = [(14,19)] if name.startswith('branch/') else [(91,92)] if name.startswith('drift/') else []
            self.assertEqual([(r['start_s'],r['end_s']) for r in d['jumps']],expected)
        clean,altered = (data['synthetic'][k] for k in ('clean','injected'))
        for r in (clean,altered):
            self.assertEqual(r['matched'],r['stations'])
            self.assertEqual(r['branches']['checked_pairs'],36000)
            self.assertFalse(r['issues'])
        self.assertFalse(clean['branches']['jumps'])
        self.assertEqual([r['end_s'] for r in altered['branches']['jumps']],
                         [site[k] for site in data['targets'] for k in ('first_s','return_s')])
