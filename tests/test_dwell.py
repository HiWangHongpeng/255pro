import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tools.dwell import SCENARIOS, compare, generate, passages
from tools.replay_gaps import playback
from tools.stationary import screen


class PairedDwells(unittest.TestCase):
    def test_same_course_and_points(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            generate(folder)
            for label in ('moving', 'still'):
                filename = label+'.gpx'
                self.assertEqual((folder/filename).read_bytes(),
                                 (Path('docs/measurements/stationary')/filename).read_bytes())
            route = playback(folder/'moving.gpx')
            for name, durations in SCENARIOS.items():
                points = playback(folder/f'{name}.gpx')
                self.assertEqual(len(points), 72)
                self.assertEqual(points.count(route[11]), durations[0]+1)
                self.assertEqual(points.count(route[23]), durations[1]+1)
                self.assertEqual(list(dict.fromkeys(points)), route[:72-sum(durations)])

    def test_original_recording(self):
        data = json.loads(Path('docs/measurements/stationary/ordinary.json').read_text())
        fit = data['runfield']['fit']
        parsed = passages(fit['matches'], (15, 15))
        self.assertEqual([row['interval']['gap_s'] for row in parsed['crossings']], [13, 14])
        self.assertEqual(max(g['advance'] for g in parsed['long']), 10)
        self.assertEqual(len(parsed['long']), fit['over_5s']-1)  # 另有末点到计时停止的间隔。

    def test_skipped_stop_or_resume(self):
        exact = passages([(13, [11, 15]), (27, [27])], (15, 15))
        for a, b in [(10, 27), (11, 28), (29, 30)]:
            other = passages([(14, [a]), (27, [b])], (15, 15))
            self.assertFalse(compare(exact, other)[0]['comparable'])
        other = passages([(12, [11]), (27, [27])], (15, 15))
        self.assertEqual(compare(exact, other)[0]['delta_s'], -1)
        with self.assertRaises(ValueError):
            compare(exact, passages([(12, [11]), (27, [27])], (5, 25)))

    def test_repeated_writes_and_order(self):
        sample = passages([(12, [11]), (17, [15]), (27, [27]), (33, [27])], (15, 15))
        self.assertEqual(sample['crossings'][0]['interval']['gap_s'], 10)
        self.assertEqual([g['advance'] for g in sample['long']], [1, 0])
        for data in [[(11, [11])], [(10, [10]), (13, [11, 27])],
                     [(2, [2]), (3, [1])], [(2, [1]), (1, [2])],
                     [(2, []), (3, [2])], [(1, [0]), (2, [72])]]:
            with self.subTest(data=data), self.assertRaises(ValueError):
                passages(data, (15, 15))

    def test_duplicate_endpoint_not_compared(self):
        for t in (14, 27):
            matches = [(14, [11]), (t, [11 if t == 14 else 27]), (27, [27])]
            sample = passages(matches, (15, 15))
            self.assertFalse(sample['crossings'][0]['exact'])

    def test_control_trace(self):
        lines = ['start 200', 'play 600'] + [f'sample {725+250*i} 0' for i in range(336)]
        lines += ['stop 84600', 'save 85000']
        self.assertEqual(screen(lines, True, control=True), (600, [[125, 0]], 250))
        with self.assertRaises(ValueError):
            screen(lines, True)
        lines[3] = 'sample 975 1'
        with self.assertRaises(ValueError):
            screen(lines, True, control=True)
