import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools.activity_fit import distance_m
from tools.branch_trial import generate, playback, review
from bundle import digest


class BranchReplay(unittest.TestCase):
    def test_route_must_match(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'drift.gpx'
            with self.assertRaisesRegex(ValueError,'固定的香港'):
                generate(Path('demo/route.gpx'),path)
            self.assertFalse(path.exists())
            path.write_text('invalid')
            with self.assertRaisesRegex(ValueError,'六秒漂移'):
                review(path.parent)

    def test_drift_is_limited_to_six_samples(self):
        with TemporaryDirectory() as tmp:
            src = Path(tmp)/'input.gpx'
            dst = Path(tmp)/'drift.gpx'
            # 一条直线即可检查按里程插值、时间轴、偏移持续时长与恢复位置。
            src.write_text('<gpx><trk><trkseg><trkpt lon="0" lat="0"><ele>1</ele></trkpt>'
                           '<trkpt lon="1" lat="0"><ele>2</ele></trkpt></trkseg></trk></gpx>')
            with patch('tools.branch_trial.SAMPLE',digest(src)):
                generate(src,dst)
            points = playback(dst)
            self.assertEqual(len(points),65)
            self.assertEqual([i for i,(_,x) in enumerate(points) if x>.1],list(range(13,19)))
            for i,wanted in ((0,351),(12,375),(13,51320),(18,51330),(19,377),(64,467)):
                self.assertAlmostEqual(points[i][1]*111320,wanted,places=3)
            self.assertAlmostEqual(distance_m(points[12],points[19]),2,places=2)


class SimulatorEvidence(unittest.TestCase):
    def test_spike_and_return(self):
        root = Path('docs/measurements/branch')
        self.assertIn('SPIKE total=4 wrong=4 held=0 recovered=3',(root/'before.txt').read_text())
        self.assertIn('SPIKE total=4 wrong=0 held=4 recovered=4',(root/'field.txt').read_text())

    def test_profile_marker_in_regular_field(self):
        import numpy as np
        from PIL import Image
        root = Path('docs/measurements/branch')
        # 64 色模拟器上的剖面标线为橙色。只检查剖面标线与当前位置，文字由人工读取。
        for version,expected in [('old',[[51],[208],[]]),('new',[[51],[],[51]])]:
            for stamp,columns in zip((9,16,22),expected,strict=True):
                with self.subTest(version=version,second=stamp):
                    with Image.open(root/f'{version}-{stamp}.png') as image:
                        self.assertEqual(image.size,(260,260))
                        rgb = np.asarray(image.convert('RGB'))
                    marker = (rgb[162:188]==[255,170,0]).all(axis=2)
                    self.assertEqual(np.flatnonzero(marker.all(axis=0)).tolist(),columns)
                    self.assertTrue((rgb[128:133,128:133]==[255,0,0]).all())

    def test_saved_drift_and_recording_warnings(self):
        data = json.loads(Path('docs/measurements/branch/results.json').read_text())
        for version,gaps in [('old',[9,9,6,10]),('new',[9,6,7,6,10])]:
            with self.subTest(version=version):
                result = data['trials'][version]
                self.assertEqual(result['drift_indices'],[13,14])
                self.assertEqual([g['timer_s'] for g in result['gaps']],gaps)
                self.assertEqual(result['finish']['first_lap_to_session_m'],0)
                self.assertAlmostEqual(result['finish']['lap_to_session_m'],64.92)
                self.assertIn('活动摘要终点只与较早一圈重合',result['issues'])
