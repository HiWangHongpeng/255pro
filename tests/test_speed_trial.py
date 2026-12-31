from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from xml.etree import ElementTree as ET

from tools.activity_fit import distance_m
from tools.field_memory import summarize, templates
from tools.paired_fields import observations
from tools.replay_gaps import playback
from tools.speed_report import plot, render
from tools.speed_trial import ORDERS, distance_at, generate, intervals, summary


class SpeedTrials(unittest.TestCase):
    def test_same_endpoints_and_reversed_speed(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            generate(folder)
            a, b = [playback(folder/f'{key}.gpx') for key in ORDERS]
            self.assertEqual(len(a), 151)
            self.assertEqual((a[0], a[-1]), (b[0], b[-1]))
            for points, speeds in zip((a, b), ORDERS.values()):
                for i, point in enumerate(points):
                    self.assertAlmostEqual(distance_m(points[0], point), distance_at(i, speeds), places=3)
                self.assertAlmostEqual(distance_m(points[0], points[75]), speeds[0]*75, places=3)

    def test_edges_duplicates_and_change(self):
        times = [3, 5, 15, 70, 80, 90, 90, 100, 105, 145, 150, 161]
        indices = [3, 5, 15, 70, 80, 89, 90, 100, 105, 145, 150, 150]
        fixes, spans = intervals([(s, [i]) for s, i in zip(times, indices)], 'accelerate')
        self.assertEqual(len(fixes), len(spans)+1)
        self.assertEqual(spans[0]['exclude'], 'edge_or_switch')
        self.assertEqual(spans[3]['exclude'], 'edge_or_switch')
        self.assertEqual(spans[-1]['exclude'], 'repeat')
        self.assertEqual(sum(r.get('exclude') == 'same_second' for r in spans), 3)
        self.assertEqual([r['count'] for r in summary(spans)], [2, 2])
        self.assertEqual(spans[1]['span_m'], 15)
        self.assertEqual(spans[7]['span_m'], 22.5)

    def test_unmatched_or_reversed(self):
        for ids in [[], [6, 7], [151], [3]]:
            with self.assertRaises(ValueError):
                intervals([(5, [5]), (6, ids)], 'decelerate')
        with self.assertRaises(ValueError):
            summary(intervals([(5, [5]), (15, [15])], 'accelerate')[1])

    def test_summary_and_two_axes(self):
        runs = {}
        for key in ORDERS:
            positions = [(t+1, [t]) for t in range(0, 151, 10)]
            fixes, spans = intervals(positions, key)
            stats = summary(spans)
            self.assertEqual([r['median_s'] for r in stats], [10, 10])
            self.assertEqual([r['median_m'] for r in stats], [15, 45])
            run = dict(fit=dict(crosscheck=dict(actions=dict(stop=[160]))), fixes=fixes,
                       spans=spans, by_speed=stats)
            runs[key] = dict(map=run, control=run)
        report = dict(runs=runs)
        for axis in [False, True]:
            ET.fromstring(plot(report, axis))
        page = render(report)
        self.assertEqual(page.count('<details>'), 4)
        self.assertNotIn('<script', page)
        self.assertIn('按输入距离', page)

    def test_clock_duration(self):
        lines = ['start 600', 'play 1000'] + [
            f'sample {1125+250*i} {int(4 <= i < 600)}' for i in range(640)]
        lines += ['stop 161000', 'save 161400']
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'run.ui'
            path.write_text('\n'.join(lines))
            zero, ui = observations(path, 'map', 160)
            self.assertEqual((zero, ui['max_sample_gap_ms']), (1000, 250))
            with self.assertRaises(ValueError):
                observations(path, 'map', 84)

    def test_unknown_pixels_do_not_produce_a_peak(self):
        values = list(templates().values())
        self.assertTrue({5.3, 116.8, 117.6, 118.7}.issubset(values))
        self.assertEqual(summarize(values)['max_displayed_kB'], max(values))
        self.assertIsNone(summarize([*values, None])['max_displayed_kB'])
