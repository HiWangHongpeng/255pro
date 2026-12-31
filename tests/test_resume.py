import json
from importlib.util import find_spec
from pathlib import Path
import random
from types import SimpleNamespace
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools.activity_fit import coverage, timed_records, timer_segments
from tools.boundary_trial import common_spans
from tools.resume_report import render
from tools.resume_trial import expected, GROUPS, review


def point(t, valid=True):
    return SimpleNamespace(timestamp=t*1000,position_lat=22,position_long=114 if valid else None)


def segments(rows, windows):
    return timer_segments(list(timed_records(rows, windows)), windows)


class Segments(unittest.TestCase):
    def test_pause_straddling_gap(self):
        spans = [(0,8000),(15000,23000)]
        rows = [point(i) for i in (0,4,9,14,19,23)]
        left,right = segments(rows,spans)
        self.assertEqual(coverage([r.timestamp for r in rows],spans)['max_gap_s'],8)
        self.assertEqual((left['last_delay_s'],right['first_delay_s']),(4,4))
        self.assertEqual(left['over_5s']+right['over_5s'],0)
        self.assertEqual(left['start_strip'],'P---P----')
        self.assertEqual(right['start_strip'],'----P---P')
        self.assertEqual(right['start_strip'],right['end_strip'])

    def test_exact_limit_and_duplicate_records(self):
        rows = [point(10),point(15,False),point(15),point(15,False),point(16,False),
                point(21),point(26)]
        row, = segments(rows,[(10000,26000)])
        self.assertEqual((row['record_seconds'],row['position_seconds']),(5,4))
        self.assertEqual((row['max_gap_s'],row['over_5s']),(6,1))
        self.assertEqual(row['start_strip'],'P----PR----P-')
        self.assertEqual(row['end_strip'],'-PR----P----P')
        self.assertEqual(row['first_delay_s'],0)

    def test_missing_entire_segment_and_shared_second(self):
        a,b,c = segments([point(2),point(17,False)],[(0,2000),(2000,4000),(11000,18000)])
        self.assertTrue(a['shared_end'] and b['shared_start'])
        self.assertFalse(c['shared_end'] or c['shared_start'])
        self.assertEqual((a['end_strip'],b['start_strip']),('--P','P--'))
        self.assertIsNone(c['first_delay_s'])
        self.assertIsNone(c['last_delay_s'])
        self.assertEqual((c['over_5s'],c['max_gap_s']),(1,7))
        page = render([('<匿名>',dict(timer_segments=[a,b,c],over_5s=1))])
        for text in ('&lt;匿名&gt;','与相邻段共用','整段没有定位','第 17 秒，有记录但无定位'):
            self.assertIn(text,page)
        self.assertNotIn('<script',page)

    def test_per_window_matches_standalone_coverage(self):
        rng = random.Random(255)
        spans = [(1000,14000),(14000,19000),(25000,48000),(60000,66000)]
        for _ in range(80):
            rows = [point(t,rng.random()<.65) for t in sorted(rng.choices(range(70),k=24))]
            times = [r.timestamp for r in rows if r.position_long is not None]
            for window,row in zip(spans,segments(rows,spans),strict=True):
                ref = coverage(times,[window])
                for key in ('max_gap_s','over_5s'):
                    self.assertEqual(row[key],ref[key])
                self.assertEqual(len(row['start_strip']),min(13,(window[1]-window[0])//1000+1))


class ResumeTrial(unittest.TestCase):
    def test_correct_plan_required(self):
        one = dict(start=3,play=251,pause1=15010,resume1=36004,lap=65011,stop=119002,save=119352)
        two = dict(one,pause2=92001,resume2=103001)
        self.assertEqual(len(expected('two-map',two)),6)
        self.assertEqual(len(expected('one-control',one)),4)
        for case,raw in [('one-map',two),('two-map',one),('two-control',dict(two,stop=117900))]:
            with self.assertRaises(ValueError):
                expected(case,raw)

    def test_common_points_need_all_groups(self):
        def track(mid,windows=((0,15),)):
            return dict(fixes=[(1,1),*mid,(12,12)],windows=windows)
        traces = {k:track([(7,7)]) for k in GROUPS}
        self.assertEqual(common_spans(traces)[0]['indices'],[1,7])
        traces['one-control'] = track([(5,5),(9,9)])
        result, = common_spans(traces)
        self.assertEqual(result['indices'],[1,12])
        self.assertEqual(result['two-map']['intervals_s'],[6,5])
        self.assertEqual(result['one-control']['intervals_s'],[4,4,3])
        traces['two-map'] = track([(7,7)],((0,2),(5,15)))
        self.assertEqual(common_spans(traces),[])
        with self.assertRaises(ValueError):
            common_spans({'alone':track([])})

    def test_no_duplicate_fit(self):
        with TemporaryDirectory() as folder,patch('tools.resume_trial.BEND_SHA','x'), \
                patch('tools.resume_trial.playback'),patch('tools.resume_trial.digest',return_value='x'):
            with self.assertRaisesRegex(ValueError,'单独保存'):
                review(Path(folder))

    def test_saved_comparison_preserves_mismatched_endpoints(self):
        data = json.loads(Path('docs/measurements/resume/results.json').read_text())
        trials = data['trials']
        self.assertEqual(set(trials),set(GROUPS))
        self.assertEqual(len({v['decoded']['sha256'] for v in trials.values()}),4)
        for k,r in trials.items():
            self.assertEqual(r['timer_gps'],r['matched'])
            self.assertEqual(len(r['timer_segments']),len(r['decoded']['actions']['pause'])+1)
            self.assertIn('活动摘要终点只与较早一圈重合',r['issues'])
            self.assertTrue(all(g['timer_s']==6 for g in r['gaps']))
        self.assertEqual(common_spans({k:dict(fixes=r['fixes'],
                        windows=[(s['start_s'],s['end_s']) for s in r['timer_segments']])
                        for k,r in trials.items()}),data['common_spans'])
        self.assertEqual(data['common_spans'],[])
        for key in ('two-map','two-control'):
            self.assertEqual([g['kind'] for g in trials[key]['compare_field']],['unresolved']*2)
        self.assertEqual([g['kind'] for g in trials['two-map']['compare_pause']],['shared']*2)


@unittest.skipUnless(find_spec('fit_tool'),'需要 fit-tool==0.10.0')
class CompactFit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from tools.heart_replay import write_fixture
        cls.folder = TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        cls.path = Path(cls.folder.name)/'sample.fit'
        write_fixture([(114+i/20000,22,100) for i in range(401)],cls.path)

    def test_compact_report_agrees_with_full_decode(self):
        from tools.activity_fit import inspect,read_activity
        actual = inspect(self.path)
        with patch('tools.activity_fit.read_activity',side_effect=lambda p,**kw:read_activity(p)):
            self.assertEqual(actual,inspect(self.path))
        self.assertEqual(actual['timer_segments'][0]['position_seconds'],401)
        self.assertEqual(actual['hr_samples'],401)

    def test_compact_never_ignores_extra_data(self):
        from tools.activity_fit import decode_activity
        data = self.path.read_bytes()
        with self.assertRaisesRegex(ValueError,'CRC'):
            decode_activity(data[:-1]+bytes([data[-1]^1]),compact=True)
        # 两个合法文件拼接后整个缓冲区的 CRC 仍然为零。
        with self.assertRaisesRegex(ValueError,'额外 FIT 段'):
            decode_activity(data+data,compact=True)
