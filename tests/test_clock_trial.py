import json
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase

from tools.clock_trial import CASES, schedule
from tools.fit_crosscheck import check_timing
from tools.outdoor import compare_clocks


def sample(*entries):
    return [dict(kind=kind, at_s=t) for kind, t in entries]


class Clocks(TestCase):
    def test_cumulative_error_despite_individual_matches(self):
        host = sample(('pause', 9), ('resume', 15), ('manual', 25),
                      ('pause', 31), ('resume', 37), ('stop', 50))
        events = sample(('pause', 10), ('resume', 15), ('manual', 25),
                        ('pause', 32), ('resume', 37), ('stop', 50))
        fit = dict(elapsed_s=50, timer_s=40.001, timeline=dict(actions=events))
        matched, report = compare_clocks(iter(host), fit)
        self.assertEqual(len(matched['matched']), 6)
        self.assertEqual(report['observed']['pauses_s'], [6, 6])
        self.assertEqual(report['events']['timer_s'], 40)
        self.assertEqual(report['pause_deltas_s'], [-1, -1])
        self.assertEqual(report['summary_minus_observed'],
                         dict(elapsed_s=0, paused_s=-2.001, timer_s=2.001))
        self.assertEqual(report['summary_minus_events']['timer_s'], .001)
        self.assertEqual(report['outside_tolerance'], ['paused_s', 'timer_s'])
        fit['timer_s'] = 40
        self.assertEqual(compare_clocks(host, fit)[1]['outside_tolerance'], [])

    def test_missing_pause_is_not_paired_by_index(self):
        host = sample(('pause', 9), ('resume', 15), ('pause', 31), ('resume', 37), ('stop', 50))
        fit = dict(elapsed_s=50, timer_s=44, timeline=dict(actions=host[2:]))
        matched, report = compare_clocks(host, fit)
        self.assertEqual(len(matched['missing']), 2)
        self.assertNotIn('pause_deltas_s', report)
        self.assertEqual(report['summary_minus_observed']['timer_s'], 6)
        self.assertEqual(report['events']['pauses_s'], [6])

    def test_no_pause(self):
        events = sample(('stop', 50))
        fit = dict(elapsed_s=50.2, timer_s=50.2, timeline=dict(actions=events))
        report = compare_clocks(sample(('stop', '50.1')), fit)[1]
        self.assertEqual(report['pause_deltas_s'], [])
        self.assertEqual(report['summary_minus_observed']['timer_s'], .1)

    def test_session_decoding(self):
        msg = SimpleNamespace(name='session', timestamp=None, start_time=631065601000,
                              total_timer_time=38, total_elapsed_time=50, total_distance=200,
                              start_position_lat=None, start_position_long=None,
                              end_position_lat=None, end_position_long=None)
        raw = dict(start_time=1, total_timer_time=38, total_elapsed_time=50, total_distance=200)
        check_timing({'session_mesgs': [raw]}, [msg])
        for key in ('total_elapsed_time', 'total_timer_time', 'start_time'):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                check_timing({'session_mesgs': [{**raw, key: raw[key]+1}]}, [msg])

    def test_same_pause_duration(self):
        common = dict(start=0, play=250, stop=50000, save=50350)
        twice = dict(common, pause1=9000, resume1=15000, pause2=31000, resume2=37000)
        once = dict(common, pause1=9000, resume1=21000)
        for case, raw in [('zero', dict(common, lap=25000)), ('one', dict(once, lap=25000)),
                          ('two', dict(twice, lap=25000)), ('single', twice)]:
            events, planned = schedule(case, raw)
            self.assertEqual(planned, 50 if case=='zero' else 38)
            self.assertEqual(events[-1], dict(kind='stop', at_s=50))
            with self.assertRaises(ValueError):
                schedule(case, {**raw, 'stop': 47000})
        with self.assertRaises(ValueError):
            schedule('two', twice)

    def test_timer_sources(self):
        from tools.activity_fit import duration_sources
        lap1 = SimpleNamespace(total_timer_time=14.125, total_elapsed_time=19.5)
        lap2 = SimpleNamespace(total_timer_time=24.375, total_elapsed_time=30.5)
        session = SimpleNamespace(total_timer_time=38.5, total_elapsed_time=50)
        activity = SimpleNamespace(total_timer_time=38.5)
        def sources():
            return duration_sources([lap1, lap2], session, activity)

        good = sources()
        self.assertEqual(good['lap_pauses_ms'], [5375, 6125])
        self.assertEqual(good['session_pause_ms'], 11500)
        self.assertEqual(good['lap_sum_minus_session_ms'], 0)
        self.assertEqual(good['activity_minus_session_ms'], 0)
        self.assertEqual(good['issues'], [])
        activity.total_timer_time += .002
        session.total_elapsed_time -= .006
        self.assertEqual(sources()['issues'], [])
        activity.total_timer_time += .001
        session.total_elapsed_time -= .001
        self.assertEqual(len(sources()['issues']), 2)
        activity.total_timer_time = None
        lap1.total_elapsed_time = None
        missing = sources()
        self.assertIsNone(missing['activity_minus_session_ms'])
        self.assertIsNone(missing['lap_sum_minus_session_ms'])
        self.assertEqual(missing['lap_pauses_ms'], [None, 6125])
        self.assertEqual(len(missing['issues']), 1)

    def test_activity_decoding(self):
        msg = SimpleNamespace(name='activity', timestamp=None, total_timer_time=50.0)
        with self.assertRaisesRegex(ValueError, 'total_timer_time'):
            check_timing({'activity_mesgs':[dict(total_timer_time=49.999)]}, [msg])

    def test_historical_samples(self):
        old = json.loads(Path('docs/measurements/clock/previous.json').read_text())
        self.assertEqual(len(old), 26)
        self.assertEqual(len({r['trial'] for r in old.values()}), len(old))
        self.assertEqual(sum(bool(r['issues']) for r in old.values()), 7)
        for row in old.values():
            durations = row['durations']
            self.assertEqual(durations['issues'], [])
            self.assertEqual(durations['activity_minus_session_ms'], 0)
            self.assertEqual(sum(durations['lap_pauses_ms']), durations['session_pause_ms'])
        clocks = [r['comparison'] for r in old.values() if 'comparison' in r]
        self.assertEqual(len(clocks), 4)
        for clock in clocks:
            self.assertEqual(clock['outside_tolerance'], ['paused_s', 'timer_s'])
            self.assertEqual(len(clock['pause_deltas_s']), 2)

    def test_replay_data(self):
        folder = Path('docs/measurements/clock')
        report = json.loads((folder/'results.json').read_text())
        programs = json.loads((folder/'programs.json').read_text())
        self.assertEqual(report['input_sha256'], programs['bend.gpx'])
        self.assertNotEqual(programs['map.prg'], programs['control.prg'])
        self.assertEqual(set(report['trials']), set(CASES))
        seen = set()
        for case, pair in report['trials'].items():
            self.assertEqual(set(pair), {'map', 'control'})
            for row in pair.values():
                seen.add(row['decoded']['sha256'])
                self.assertTrue(row['decoded']['timing_agrees'])
                self.assertEqual(row['operations']['missing'], [])
                self.assertEqual(row['operations']['extra'], [])
                self.assertEqual(row['duration_sources']['issues'], [])
                expected, planned = schedule(case, row['commands_ms'])
                self.assertEqual(len(expected), len(row['operations']['matched']))
                self.assertEqual(row['clock']['planned_timer_s'], planned)
                if case != 'single':
                    self.assertEqual(row['finish']['first_lap_to_session_m'], 0)
                    self.assertGreater(row['finish']['lap_to_session_m'], 30)
                    self.assertTrue(any('终点' in s for s in row['issues']))
                if case == 'two':
                    self.assertTrue(any('净计时与计划' in s for s in row['issues']))
        self.assertEqual(len(seen), 8)
