import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase

from tools.activity_fit import event_samples
from tools.boundary_trial import KEYS, SCHEDULE, SLOW_SHA, commands, common_spans, issues, review


def record(t, position=True, heart=105, cadence=80):
    return SimpleNamespace(timestamp=t*1000, position_lat=22 if position else None,
                           position_long=114, heart_rate=heart, cadence=cadence)


def action(kind, t):
    return dict(kind=kind, at_s=t)


class EventSamples(TestCase):
    def test_separate_streams_and_exclude_paused_records(self):
        records = [record(101), record(104), record(105, False, 119, 0), record(106),
                   record(109), record(110, False, 0, None), record(111, False),
                   record(113, True, None), record(113), record(115)]
        actions = [action('pause', 5), action('resume', 10), action('distance', 13), action('stop', 15)]
        start, pause, resume, lap, stop = event_samples(records, [(100000,105000), (110000,115000)], actions)
        self.assertEqual(start['position'], dict(before_s=None, at_count=0, after_s=1))
        self.assertEqual(pause['position'], dict(before_s=1, at_count=0, after_s=None))
        self.assertEqual(pause['heart_rate']['at_count'], 1)
        self.assertEqual(pause['cadence']['at_count'], 0)
        self.assertEqual(resume['position'], dict(before_s=None, at_count=0, after_s=3))
        self.assertEqual(resume['heart_rate'], dict(before_s=None, at_count=0, after_s=1))
        self.assertEqual(lap['position'], dict(before_s=None, at_count=2, after_s=2))
        self.assertEqual(lap['heart_rate'], dict(before_s=2, at_count=1, after_s=2))
        self.assertEqual(stop['position'], dict(before_s=2, at_count=1, after_s=None))

    def test_no_position_in_middle_window(self):
        actions = [action('pause', 5), action('resume', 7), action('manual', 8),
                   action('pause', 10), action('resume', 11), action('stop', 13)]
        samples = event_samples([record(1), record(6), record(12)],
                                [(0,5000), (7000,10000), (11000,13000)], actions)
        self.assertEqual(samples[3]['window'], 2)
        for i in (2, 3, 4):
            self.assertEqual(samples[i]['position'], dict(before_s=None, at_count=0, after_s=None))

    def test_ambiguous_or_outside_lap(self):
        actions = [action('pause', 5), action('resume', 5),
                   action('manual', 5), action('manual', 11), action('stop', 10)]
        rows = event_samples([record(4), record(5), record(6)], [(0,5000), (5000,10000)], actions)
        self.assertEqual([r['window'] for r in rows], [1, 1, 2, None, None, 2])
        self.assertIsNone(rows[1]['position']['after_s'])
        self.assertIsNone(rows[2]['position']['before_s'])

    def test_reject_reordered_records(self):
        with self.assertRaisesRegex(ValueError, '倒序'):
            event_samples([record(2), record(1)], [(0,3000)], [])


class BoundaryTrial(TestCase):
    def test_host_timeline(self):
        data = dict(start=10, play=270, save=152400)
        data.update({key: t*1000+10 for key, (_, t) in zip(KEYS, SCHEDULE)})
        self.assertEqual(commands(data), [action(kind, t) for kind, t in SCHEDULE])
        for change in (dict(play=10), dict(pause1=38000), dict(lap4=113000),
                       dict(lap5=130000), dict(save=155000), dict(start=False)):
            with self.assertRaises(ValueError):
                commands({**data, **change})

    def test_ambiguous_fixes_preserved_and_no_match_flagged(self):
        summary = dict(timeline=dict(issues=[]), timer_s=128, elapsed_s=152,
                       event_samples=[dict(window=1)], lap_check=dict(
                       observed=5, count_ok=True, ordered=True, timer_s_ok=True, distance_m_ok=True))
        operations = dict(missing=[], extra=[])
        trace = dict(unresolved=[dict(candidates=[36, 37])])
        self.assertEqual(issues(summary, operations, trace), [])
        trace['unresolved'].append(dict(candidates=[]))
        self.assertEqual(len(issues(summary, operations, trace)), 1)
        operations['missing'].append('resume')
        summary['lap_check']['observed'] = 4
        self.assertEqual(len(issues(summary, operations, trace)), 3)

    def test_reject_wrong_input(self):
        with TemporaryDirectory() as d:
            folder = Path(d)
            (folder/'slow.gpx').write_text('other')
            with self.assertRaisesRegex(ValueError, '固定'):
                review(folder)

    def test_adjacent_common_points(self):
        left = dict(fixes=[(1, 1), (7, 7), (9, 9)], windows=[(0, 10)])
        right = dict(fixes=[(0, 1), (5, 6), (8, 9)], windows=[(0, 10)])
        result = common_spans(dict(map=left, control=right))
        self.assertEqual(result, [dict(indices=[1, 9], map=dict(inside=[7], intervals_s=[6, 2]),
                                       control=dict(inside=[6], intervals_s=[5, 3]))])
        for middle in (None, 1, 9, 10):
            right['fixes'][1] = (5, middle)
            self.assertEqual(common_spans(dict(map=left, control=right)), [])
        right['fixes'][1] = (5, 6)
        right['windows'] = [(0, 2), (4, 10)]
        self.assertEqual(common_spans(dict(map=left, control=right)), [])

    def test_archive(self):
        folder = Path('docs/measurements/boundary')
        data = json.loads((folder/'results.json').read_text())
        inputs = json.loads((folder/'inputs.json').read_text())
        self.assertEqual(data['input_sha256'], SLOW_SHA)
        self.assertEqual(inputs['simulator_files']['slow.gpx'], SLOW_SHA)
        program = json.loads((folder.parent/'rejoin/build.json').read_text())['programs']['field.prg']
        self.assertEqual(inputs['simulator_files']['map.prg'], program['sha256'])
        traces = {}
        for name, report in data['trials'].items():
            self.assertEqual(len(commands(report['commands_ms'])), 9)
            self.assertEqual(len(report['operations']['matched']), 9)
            self.assertEqual(report['issues'], ['净计时与 128 秒计划相差超过 2 秒'])
            self.assertEqual(report['timing']['event_pause_s'], [11, 11])
            self.assertEqual([s['position']['at_count'] for s in report['samples']
                              if s['kind'] == 'resume'], [1, 1])
            a = report['decoded']['actions']
            windows = list(zip([0]+a['resume'], a['pause']+a['stop'], strict=True))
            traces[name] = dict(fixes=report['fixes'], windows=windows)
        self.assertEqual(common_spans(traces), data['common_spans'])
