import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from bundle import digest
from tools.edge_trial import footprint,generate,near_input,profile_stats,tracks
from tools.replay_gaps import playback


class EdgeTrialTests(TestCase):
    def test_leave_and_return(self):
        # 用局部线段测试输入与走廊的几何关系，离线测试不需要下载路线。
        route = [(0,0),(.003,.0003)]
        with TemporaryDirectory() as tmp:
            out = Path(tmp)/'edge.gpx'
            source = Path(tmp)/'source.gpx'
            source.write_text('<gpx><trk><trkseg><trkpt lon="0" lat="0"/>'
                              '<trkpt lon="0.003" lat="0.0003"/></trkseg></trk></gpx>')
            with self.assertRaises(ValueError):
                generate(source,out)
            with patch('tools.edge_trial.SAMPLE',digest(source)):
                generate(source,out)
            self.assertEqual(len(playback(out)),121)
            points = next(tracks(out))
        self.assertEqual(points[0],points[90])
        self.assertEqual(points[-1],route[1])
        self.assertAlmostEqual(points[45][0]*111320,-360,places=3)
        _,inside = footprint(route,250)
        self.assertTrue(inside(*points[0]))
        self.assertFalse(inside(*points[45]))
        self.assertTrue(inside(*points[90]))

    def test_coverage_requires_both_edges(self):
        from types import SimpleNamespace
        from tools.edge_trial import recorded_coverage

        def run(states):
            records = [SimpleNamespace(timestamp=i*1000,position_lat=0,position_long=i*.001)
                       for i in range(len(states))]
            track = [(0,m.position_long) for m in records]
            with patch('tools.activity_fit.read_activity',return_value=(None,[],None,[(0,4000)])), \
                    patch('tools.activity_fit.timed_records',return_value=records):
                return recorded_coverage(None,lambda x,y:states[round(x*1000)],track)
        self.assertEqual(run([True,False,True]),[[0,True],[1,False],[2,True]])
        for states in ([],[True,True],[True,False],[False,True]):
            with self.subTest(states=states),self.assertRaises(ValueError):
                run(states)

    def test_playback_delay(self):
        # 计时暂停期间 GPX 在播放。暂停 GPX 后要减掉停播时长。
        track = [(0,i*.001) for i in range(121)]
        self.assertTrue(near_input(track,track[30],30))
        self.assertTrue(near_input(track,track[68],77))
        self.assertTrue(near_input(track,track[70],80))
        self.assertFalse(near_input(track,track[80],80))

    def test_archived_trials(self):
        folder = Path('docs/measurements/edge')
        report = json.loads((folder/'results.json').read_text())
        self.assertEqual(report['outside_indices'],list(range(35,56)))
        self.assertEqual(report['tiles'],612)
        self.assertEqual(set(report['programs']),{'field.prg','app.prg'})
        variants = list(report['variants'].values())
        self.assertEqual(len(set(variants+[v['sha256'] for v in report['programs'].values()])),5)
        log = folder/'profile.csv'
        self.assertEqual(digest(log),report['profile_sha256'])
        stats = report['profile']
        text = log.read_text()
        self.assertEqual(profile_stats(text,stats['fixes']),stats)
        self.assertTrue(stats['within_memory'] and stats['enough_samples'])
        self.assertEqual(stats['recoveries'],1)
        self.assertEqual(stats['losses'],1)
        states = [v['off'] for v in stats['transitions']]
        self.assertTrue(any(states) and not states[0] and not states[-1])
        with self.assertRaises(ValueError):
            profile_stats(text.replace('NAV25,1,','NAV25,2,',1),stats['fixes'])
        names = ('map','fault','probe','control')
        self.assertEqual(len({report[n]['decoded']['sha256'] for n in names}),4)
        for name in names:
            row = report[name]
            self.assertTrue(row['decoded']['timing_agrees'])
            self.assertFalse(row['decoded']['issues'])
            self.assertFalse(row['operations']['missing'] or row['operations']['extra'])
            self.assertTrue(row['lap_check']['timer_s_ok'] and row['lap_check']['distance_m_ok'])
            self.assertEqual(row['timer_gps'],len(row['position_coverage']))
            states = [covered for _,covered in row['position_coverage']]
            self.assertTrue(states[0] and states[-1])
            self.assertIn(False,states)
            self.assertEqual(len(row['after']['manual_at_s']),1)
            self.assertEqual(row['decoded']['pauses'],1)
