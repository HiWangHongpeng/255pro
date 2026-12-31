from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase, skipUnless

from tools.activity_fit import inspect, repeated_positions
from tools.gap_report import repeat_section
from tools.repeat_trial import generate


def sample(t, meters=None):
    return SimpleNamespace(timestamp=t*1000,position_lat=22,position_long=114,distance=meters)


def series(n):
    return [sample(t,t*2) for t in range(100,100+n)]


class RepeatTests(TestCase):
    def test_strict_boundary_and_elapsed(self):
        windows = [(99000,110000)]
        self.assertEqual(repeated_positions(series(6),windows),[])
        self.assertEqual(repeated_positions(series(7),windows),[
            dict(window=1,start_s=1,end_s=7,timer_s=6,records=7,recorded_delta_m=12)])

    def test_breaks(self):
        for kind in ('duplicate','missing','missing_lat','missing_long','different_lat','different_long'):
            with self.subTest(kind):
                rows = series(13)
                if kind=='duplicate':
                    rows.insert(6,sample(106))
                elif kind=='missing':
                    del rows[6]
                else:
                    setattr(rows[6],'position_'+kind.split('_')[1],None if 'missing' in kind else 0)
                self.assertEqual(repeated_positions(rows,[(100000,112000)]),[])

    def test_no_bridging_timer_windows(self):
        self.assertEqual(repeated_positions(series(11),[(100000,105000),(105000,110000)]),[])
        rows = series(7)+[sample(t) for t in range(120,128)]
        result = repeated_positions(rows,[(100000,106000),(120000,127000)])
        self.assertEqual([r['window'] for r in result],[1,2])
        self.assertEqual([r['start_s'] for r in result],[0,20])
        self.assertEqual([r['recorded_delta_m'] for r in result],[12,None])

    def test_distance_requires_reliable_endpoints_and_monotonic_values(self):
        for i,value,expected in [(0,None,None),(6,None,None),(4,0,None),(4,float('nan'),None),
                                 (0,-1,None),(2,None,12)]:
            rows = series(7)
            rows[i].distance = value
            self.assertEqual(repeated_positions(rows,[(100000,106000)])[0]['recorded_delta_m'],expected)

    def test_page(self):
        rows = [dict(start_s=10,end_s=17,timer_s=7,records=8,recorded_delta_m=d)
                for d in (0,1.23,None)]
        page = repeat_section({'<F>':{'fit':{'repeated_positions':rows}}})
        for part in ('其中 1 段里程增加','里程增加 1.23 米','里程不变','里程无法核对','&lt;F&gt;'):
            self.assertIn(part,page)
        self.assertNotIn('<F>',page)

    @skipUnless(find_spec('fit_tool'),'需要 fit-tool')
    def test_replay_inputs(self):
        with TemporaryDirectory() as tmp:
            generate(Path(tmp))
            for key,delta in [('fixed',0),('rising',30)]:
                fit = inspect(Path(tmp)/f'{key}.fit')
                self.assertEqual(fit['over_5s'],0)
                self.assertEqual(fit['recording_seconds']['missing_record_s'],0)
                self.assertEqual(fit['hr_samples'],72)
                self.assertEqual([r['recorded_delta_m'] for r in fit['repeated_positions']],[delta]*2)
                self.assertEqual(fit['distance_m'],82+2*delta)
