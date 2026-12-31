import unittest
from importlib.util import find_spec
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from tools.activity_fit import coverage, position_gaps, timed_records
from tools.replay_gaps import compare, match, playback, report


def sample(t, valid=True):
    return SimpleNamespace(timestamp=t, position_lat=22, position_long=114 if valid else None,
                           heart_rate=100, cadence=0)


class Gaps(TestCase):
    def test_timing_and_partial_records(self):
        windows = [(1000,10000),(20000,30000)]
        active = list(timed_records([sample(6000),sample(8000,False),sample(15000),
                                     sample(22000),sample(25000)],windows))
        self.assertEqual(position_gaps(active,windows),[
            dict(start_s=5,end_s=21,timer_s=6,paused_s=10,
                 records_inside=1,heart_inside=1,cadence_inside=0)])
        self.assertEqual(position_gaps([sample(10000),sample(20000)],windows)[-1]['timer_s'],10)

    def test_position_gap_distances(self):
        first, inside, last = sample(0), sample(3000, False), sample(8000)
        first.position_long, last.position_long = 179.99999, -179.99999
        first.distance, inside.distance, last.distance = 100.5, 104, 110
        gap, = position_gaps([first, inside, last], [(0, 8000)])
        self.assertAlmostEqual(gap['displacement_m'], 2.06, places=2)
        self.assertEqual(gap['recorded_delta_m'], 9.5)
        extra = sample(0, False)
        extra.distance = 101
        same, = position_gaps([first, extra, last], [(0, 8000)])
        self.assertIn('displacement_m', same)
        self.assertNotIn('recorded_delta_m', same)
        # 里程回退、中途重置、缺端点里程时都保留有效的坐标位移。
        for mid, end in [(101, 99), (3, 110), (105, None), (103, float('nan'))]:
            inside.distance, last.distance = mid, end
            gap, = position_gaps([first, inside, last], [(0, 8000)])
            self.assertIn('displacement_m', gap)
            self.assertNotIn('recorded_delta_m', gap)

    def test_no_guessing_position_gap_endpoints(self):
        for records, windows in [
            ([sample(0), sample(0), sample(8000)], [(0, 8000)]),
            ([sample(0), sample(8000), sample(8000)], [(0, 8000)]),
            ([sample(0)], [(0, 8000)]), ([sample(8000)], [(0, 8000)]),
            ([sample(0), sample(8000)], [(0, 4000), (4000, 8000)]),
            ([sample(0), sample(8000)], [(0, 3000), (4000, 8000)])]:
            gap, = position_gaps(records, windows)
            self.assertNotIn('displacement_m', gap)
            self.assertNotIn('recorded_delta_m', gap)
        gap, = position_gaps([sample(0), sample(8000)], [(0, 8000)])
        self.assertEqual(gap['displacement_m'], 0)
        self.assertNotIn('recorded_delta_m', gap)

    def test_totals_against_coverage(self):
        rng = Random(255)
        windows = [(0,8000),(8000,15000),(18000,21500),(40000,56000)]
        for _ in range(200):
            times = sorted(rng.choices(range(0,56001,500),k=rng.randrange(20)))
            records = list(timed_records(map(sample,times),windows))
            gaps = position_gaps(records,windows)
            stats = coverage(times,windows)
            self.assertEqual(len(gaps),stats['over_5s'])
            if gaps:
                self.assertEqual(max(g['timer_s'] for g in gaps),stats['max_gap_s'])

    def test_ambiguous_and_far(self):
        route = [(0,0),(0,.001),(0,0),(0,.002),(0,.003)]
        self.assertIsNone(match(route,0,(0,0)))
        self.assertIsNone(match(route,0,(0,.003)))
        self.assertIsNone(match(route,1,(0,.0011)))
        self.assertEqual(match(route,0,(0,.002)),3)

    def test_playback_timing(self):
        with TemporaryDirectory() as d:
            path = Path(d)/'test.gpx'
            for step in [1,2]:
                path.write_text('<gpx><trk><trkseg>'+''.join(
                    f'<trkpt lat="0" lon="{i}"><time>2025-01-01T00:00:0{i}Z</time></trkpt>'
                    for i in (0,step))+'</trkseg></trk></gpx>')
                if step==1:
                    self.assertEqual(len(playback(path)),2)
                else:
                    with self.assertRaises(ValueError):
                        playback(path)

    def test_same_endpoint_comparison(self):
        def run(n,delta=0):
            return dict(fit_sha256=n,source_points=[14,21] if n==0 else [14,15,21],gaps=[dict(start_s=14,end_s=21+delta,timer_s=7+delta,
                                                source_indices=[14,21],source_span_s=7)])
        with patch('tools.replay_gaps.playback'), patch('tools.replay_gaps.report') as mock:
            mock.side_effect = [run(0,1),run(1)]
            result = compare(Path(__file__),[0,1])
            gap = result['runs'][0]['gaps'][0]
            self.assertEqual(gap['all_controls_inside'],[15])
            matched = gap['same_endpoints']
            self.assertEqual(matched,[dict(run=1,start_s=14,end_s=21,timer_delta_s=1)])
            mock.side_effect = [run(0),run(0)]
            with self.assertRaisesRegex(ValueError,'复用'):
                compare(Path(__file__),[0,1])

    @patch('tools.replay_gaps.inspect')
    @patch('tools.replay_gaps.read_activity')
    def test_ambiguous_and_absent_candidates(self,read,inspect):
        rows=[sample(1000),sample(3000),sample(4000)]
        for row,lon in zip(rows,(114,114.001,114.002)):
            row.name='record'
            row.position_long=lon
        read.return_value=(0,rows,[],[(1000,5000)])
        inspect.return_value=dict(timer_gps=3,position_gaps=[])
        route=[(22,114),(22,114.001),(22,114.003),(22,114.001)]
        data=report(Path(__file__),route,explain=True)
        self.assertEqual(data['matched'],1)
        self.assertEqual(data['unresolved'],[dict(elapsed_s=2,candidates=[1,3]),
                                              dict(elapsed_s=3,candidates=[])])
        plain=report(Path(__file__),route)
        self.assertNotIn('unresolved',plain)
        self.assertNotIn('candidate_rows',plain)
        detailed=report(Path(__file__),route,sequence=True)
        self.assertEqual(detailed.pop('candidate_rows'),[
            dict(elapsed_s=0,candidates=[0]),*data['unresolved']])
        self.assertEqual(detailed,plain)

    @patch('tools.replay_gaps.inspect')
    @patch('tools.replay_gaps.read_activity')
    def test_missing_endpoint_and_pause(self, read, inspect):
        points = [sample(1000),sample(12000)]
        for i,m in enumerate(points):
            m.name = 'record'
            m.position_long += i*.001
        read.return_value = (0,points,[],[(1000,5000),(7000,20000)])
        inspect.return_value = dict(timer_gps=2,gaps=[],position_gaps=[
            dict(start_s=0,end_s=11,paused_s=2),dict(start_s=11,end_s=19,paused_s=0)])
        route = [(22,114)]+[(0,0)]*10+[(22,114.001)]
        data = report(Path(__file__),route)
        self.assertEqual(data['matched'],2)
        for g in data['gaps']:
            self.assertNotIn('source_span_s',g)
        with self.assertRaisesRegex(ValueError,'唯一匹配'):
            report(Path(__file__),[(0,0)])

    @unittest.skipUnless(find_spec('fit_tool'),'需要 fit-tool==0.10.0')
    def test_fit(self):
        from tools.heart_replay import write_fixture
        with TemporaryDirectory() as d:
            path = Path(d)/'fixture.fit'
            route = [(22,114+i/20000) for i in range(401)]
            write_fixture([(lon,lat,100) for lat,lon in route],path)
            data = report(path,route)
            self.assertEqual(data['matched'],401)
            self.assertEqual(data['gaps'],[])


class PairedGaps(TestCase):
    def classify(self, fixes, windows=((0,20),), paused=False):
        from tools.replay_gaps import classify
        gap = dict(source_indices=[2,9],timer_s=7)
        if not paused:
            gap['source_span_s'] = 7
        target = dict(fixes=[(2,2),(9,9)],gaps=[gap])
        return classify(target,dict(fixes=fixes,windows=windows))[0]

    def test_threshold(self):
        self.assertEqual(self.classify([(2,2),(9,9)])['kind'],'shared')
        self.assertEqual(self.classify([(3,2),(8,9)])['kind'],'timing_only')
        row = self.classify([(2,2),(4,4),(9,9)])
        self.assertEqual(row['kind'],'split')
        self.assertEqual(row['other_inside'],[4])
        self.assertEqual(row['other_intervals_s'],[2,5])
        self.assertEqual(self.classify([(2,2),(3,3),(9,9)])['kind'],'still_long')

    def test_uncertain_samples(self):
        for points in [[2,3],[3,9],[2,2,9],[2,None,9],[2,5,4,9],[9,2],[2,3,9,9]]:
            with self.subTest(points=points):
                self.assertEqual(self.classify(list(enumerate(points)))['kind'],'unresolved')

    def test_cross_pause(self):
        fixes = [(2,2),(4,4),(9,9)]
        self.assertEqual(self.classify(fixes,paused=True)['kind'],'unresolved')
        self.assertEqual(self.classify(fixes,[(0,4),(7,12)])['kind'],'unresolved')
        self.assertEqual(self.classify(fixes,[(0,9),(12,15)])['kind'],'split')

    def test_repeated_target_endpoint(self):
        from tools.replay_gaps import classify
        gap = dict(source_indices=[2,9],timer_s=7,source_span_s=7)
        target = dict(fixes=[(1,2),(2,2),(9,9)],gaps=[gap])
        reference = dict(fixes=[(2,2),(9,9)],windows=[(0,10)])
        self.assertEqual(classify(target,reference)[0]['kind'],'unresolved')


class GapContext(TestCase):
    def analyze(self,windows,times,losses=()):
        from tools.activity_fit import gap_context
        active = list(timed_records(map(sample,times),windows))
        return gap_context(position_gaps(active,windows),windows,times,losses)['details']

    def test_boundaries(self):
        windows = [(1000,21000)]
        rows = self.analyze(windows,[7000,14000])
        self.assertEqual([r['kind'] for r in rows],['start_to_fix','between_fixes','fix_to_stop'])
        rows = self.analyze(windows,[1000,21000],[(6,9),(10,18)])
        self.assertEqual(rows,[dict(start_s=0,end_s=20,kind='between_fixes',
                                    loss_overlap_s=11,longest_other_s=6,records_inside=0)])

    def test_edge_timer_excludes_paused_positions(self):
        from tools.activity_fit import gap_context
        windows = [(1000,3000),(9000,19000),(24000,26000)]
        times = [0,5000,11000,18000,22000,27000]
        edges = gap_context([],windows,times)['edges']
        self.assertEqual(edges,dict(first_s=10,last_s=17,head_timer_s=4,tail_timer_s=3))
        with self.assertRaises(ValueError):
            gap_context([],windows,[5000,22000])

    def test_exclude_pauses(self):
        rows = self.analyze([(1000,6000),(16000,26000)],[3000,23000],
                            [(2.5,4),(4,16.5),(17,17.5)])
        self.assertEqual(rows[0]['loss_overlap_s'],4.5)
        self.assertEqual(rows[0]['longest_other_s'],4.5)
        rows = self.analyze([(0,4000),(16000,20000)],[0,20000],[(5,15)])
        self.assertEqual(rows[0]['loss_overlap_s'],0)
        self.assertEqual(rows[0]['longest_other_s'],4)

    def test_invalid_observations_even_without_gaps(self):
        for spans in [[(-1,2)],[(1,1)],[(3,2)],[(0,6)],[(0,3),(2,4)],[(float('nan'),2)]]:
            with self.subTest(spans=spans),self.assertRaises(ValueError):
                self.analyze([(0,5000)],[0,5000],spans)

    def test_random_loss_and_timer_intersections(self):
        rng = Random(255)
        windows = [(0,16000),(20000,27000),(32000,50000)]
        for _ in range(100):
            endpoints = sorted(rng.sample(range(51),12))
            intervals = list(zip(endpoints[::2],endpoints[1::2]))
            times = [0]+[t*1000 for t in sorted(rng.sample(range(1,51),4))]
            rows = self.analyze(windows,times,intervals)
            for row in rows:
                overlap = longest = span = 0
                for s in range(int(row['start_s']),int(row['end_s'])):
                    running = any(a<=s*1000<b for a,b in windows)
                    lost = any(a<=s<b for a,b in intervals)
                    overlap += running and lost
                    span = span+1 if running and not lost else 0
                    longest = max(longest,span)
                self.assertEqual((row['loss_overlap_s'],row['longest_other_s']),(overlap,longest))

    @patch('tools.replay_gaps.inspect')
    @patch('tools.replay_gaps.read_activity')
    def test_stall_preserves_original_fit_times(self,read,inspect):
        points = [sample(2000),sample(16000)]
        points[1].position_long += .004
        for point in points:
            point.name = 'record'
        read.return_value = (0,points,[],[(1000,20000)])
        inspect.return_value = dict(timer_gps=2,position_gaps=[
            dict(start_s=1,end_s=15,paused_s=0,timer_s=14)])
        route = [(22,114+(i-1)*.001) for i in range(20)]
        result = report(Path(__file__),route,timeline=True,stalls=[(3,13)])
        self.assertEqual(result['fixes'],[(1,1),(15,5)])
        self.assertEqual(result['gaps'][0]['timer_minus_source_s'],10)
        for stalls in ([(5,7),(6,8)],[(1,20)],[(6,5)]):
            with self.assertRaisesRegex(ValueError,'停播'):
                report(Path(__file__),route,stalls=stalls)
