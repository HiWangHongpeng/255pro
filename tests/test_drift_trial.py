import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from PIL import Image

from bundle import digest
from tools.branch_trial import generate,playback
from tools.drift_trial import checks,marker,SECONDS,SHOTS,TAGS


class SustainedDrift(TestCase):
    def test_trajectory(self):
        with TemporaryDirectory() as folder:
            src = Path(folder)/'real.gpx'
            dst = src.with_name('drift.gpx')
            src.write_text('<gpx><trk><trkseg><trkpt lon="0" lat="0"><ele>1</ele></trkpt>'
                           '<trkpt lon="1" lat="0"><ele>2</ele></trkpt></trkseg></trk></gpx>')
            with patch('tools.branch_trial.SAMPLE',digest(src)):
                generate(src,dst,sustained=True)
            points = playback(dst)
            self.assertEqual(len(points),128)
            self.assertEqual([i for i,(_,x) in enumerate(points) if x>.1],list(range(13,91)))
            for i,expected in ((0,351),(12,375),(13,51320),(18,51330),(23,51320),
                               (90,51326),(91,377),(127,449)):
                self.assertAlmostEqual(points[i][1]*111320,expected,places=3)

    def test_classification(self):
        image = Image.new('RGB',(260,260))
        self.assertEqual(marker(image),'hidden')
        for x,expected in ((51,'start'),(208,'end'),(134,'other')):
            image.paste((255,170,0),(x,162,x+1,188))
            self.assertEqual(marker(image),expected)
            image.paste((0,0,0),(x,162,x+1,188))
        screen = dict(states=['start']*14+['hidden']*78+['start']*27,red_missing=[],stored_drift_s=[16])
        self.assertFalse(checks('drift-new',screen))
        self.assertTrue(checks('drift-old',screen))
        screen['states'][78] = 'end'
        self.assertTrue(checks('drift-new',screen))
        self.assertFalse(checks('drift-old',screen))
        screen['red_missing'] = [21]
        self.assertTrue(checks('drift-old',screen))

    def test_recorded(self):
        folder = Path('docs/measurements/drift')
        data = json.loads((folder/'report.json').read_text())
        self.assertLessEqual(data['skew_ms'],250)
        gpx = set()
        for tag,base in zip(TAGS,('pulse','drift'),strict=True):
            run = data['runs'][tag]
            gpx.add(run['gpx'])
            program = json.loads((folder.parent/base/'package.json').read_text())['programs']['field.prg']
            self.assertEqual(run['program'],program['sha256'])
            self.assertTrue(run['decoded']['timing_agrees'] and run['fit']['crc'])
            self.assertFalse(run['operations']['extra'] or run['operations']['missing'])
            screen = run['screen']
            self.assertEqual(len(screen['states']),SECONDS)
            if tag=='drift-new':
                self.assertFalse(checks(tag,screen))
            else:
                self.assertIn('end',screen['states'][75:90])
                self.assertEqual(screen['states'][6:12],['start']*6)
                self.assertFalse(any(i>3 for i in screen['red_missing']))
                self.assertTrue(screen['stored_drift_s'])
                if any(s!='start' for s in screen['states'][96:]):
                    self.assertIn(tag+' 漂移前或返回后未稳定显示去程进度',data['issues'])
            for i in SHOTS:
                self.assertEqual(screen['screens_ms'][str(i)],screen['frame_ms'][i])
                with Image.open(folder/f'{tag}-{i}.png') as image:
                    self.assertEqual(marker(image),screen['states'][i])
            self.assertEqual(data['memory'][tag]['samples'],4*SECONDS)
            self.assertEqual(data['memory'][tag]['unknown'],0)
        self.assertEqual(len(gpx),1)
