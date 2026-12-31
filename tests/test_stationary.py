from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tools.stationary import generate, playback, screen, trace


class StationaryTests(unittest.TestCase):
    def test_only_pause_coordinates_differ(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            route = root/'source.gpx'
            route.write_text('<gpx><trk><trkseg><trkpt lat="22" lon="114"/>'
                             '<trkpt lat="22.01" lon="114"/></trkseg></trk></gpx>')
            generate(route, root)
            a = playback(root/'moving.gpx')
            b = playback(root/'still.gpx')
            self.assertEqual(len(a), 72)
            self.assertEqual(len(set(a)), 72)
            self.assertEqual(b, a[:12] + [a[11]]*15 + a[12:24] + [a[23]]*15 + a[24:42])
            with self.assertRaisesRegex(ValueError, '长度'):
                generate(root/'moving.gpx', root)

    def test_clock_and_screen_changes(self):
        lines = ['start 600', 'play 1000'] + [
            f'sample {1125+250*i} {int(4 <= i < 300)}' for i in range(336)]
        lines += ['stop 85000', 'save 85400']
        self.assertEqual(screen(lines, True), (1000, [[125, 0], [1125, 1], [75125, 0]], 250))
        with self.assertRaisesRegex(ValueError, '屏幕采样'):
            screen(lines[:10]+lines[11:], True)
        with self.assertRaisesRegex(ValueError, '操作'):
            screen(lines, False)

    def test_blank_and_permanently_red_are_inconclusive(self):
        for red in (0, 1):
            lines = ['play 0'] + [f'sample {i*250+125} {red}' for i in range(336)]
            with self.subTest(red=red), self.assertRaisesRegex(ValueError, '红点'):
                screen(lines, False)

    def test_repeat_and_snapshot_do_not_conflate(self):
        data = trace(['600 FIX49,0,2,1,0,1', '1200 FIX49,40,2,1,1,1',
                      '1230 DRAW49,70,1', '4100 PEEK49,2940,2,1,11',
                      '6260 EXP49,5043,5003', '6300 DRAW49,5080,0',
                      '6400 FIX49,5180,null,0,0,0'], 1000)
        self.assertEqual((data['accepted'], data['repeated']), (1, 1))
        self.assertEqual(data['expiry_ms'], [[5260, 5003]])
        self.assertEqual(data['snapshots'], [[3100, 2, 1, 11]])

    def test_reject_early_or_inconsistent_expiry(self):
        for event in ('EXP49,5000,4999', 'EXP49,5020,5000', 'FIX49,2,1,1,0,1',
                      'FIX49,10,2,0,0,1', 'FIX49,10,null,0,1,0'):
            with self.subTest(event=event), self.assertRaises(ValueError):
                trace(['0 FIX49,1,2,1,0,1', '7 DRAW49,8,1', '5000 '+event], 0)

    def test_no_navigation_from_polling_only(self):
        with self.assertRaisesRegex(ValueError, '有效定位'):
            trace(['100 PEEK49,12,2,1,20', '101 DRAW49,13,0'], 0)
