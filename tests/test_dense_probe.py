import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from bundle import digest
from tools.dense_probe import COUNT, WINDOW_SHA, profile_stats, review, window


class DenseProbeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = Path('docs/measurements/dense-probe')
        cls.path = folder/'profile.csv'
        cls.text = cls.path.read_text()
        cls.report = json.loads((folder/'stats.json').read_text())
        cls.fixes = cls.report['profile']['fixes']

    def test_reproduce(self):
        self.assertEqual(digest(self.path),self.report['profile_sha256'])
        self.assertEqual(WINDOW_SHA,self.report['window_sha256'])
        result = profile_stats(self.text,self.fixes)
        self.assertEqual(result,self.report['profile'])
        self.assertEqual(result['input_minus_fixes'],COUNT-self.fixes)
        self.assertTrue(result['within_memory'] and result['lost_after'])
        self.assertEqual([p['key'] for p in result['navigation']['pages']],[40012,50012,50013])

    def test_inputs(self):
        with self.assertRaises(ValueError):
            window(Path('demo/route.gpx'),None)
        with self.assertRaises(ValueError):
            profile_stats(self.text,self.fixes+1)

    def test_mixed_artifacts(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            gpx = root/'window.gpx'
            gpx.write_text('<gpx><trk><trkseg>'
                           '<trkpt lat="1" lon="2"><time>2025-01-01T00:00:00Z</time></trkpt>'
                           '<trkpt lat="1" lon="3"><time>2025-01-01T00:00:01Z</time></trkpt>'
                           '</trkseg></trk></gpx>')
            manifest = root/'report.json'
            spec = json.loads(Path('docs/measurements/dense-package.json').read_text())
            manifest.write_text(json.dumps(spec))
            for name in ('field','probe','control'):
                (root/(name+'.prg')).write_text(name)
            (root/'profile.csv').write_text(self.text)
            for name in ('diagnostic','release','repeat','control'):
                (root/(name+'.fit')).write_text('duplicate')
            with self.assertRaisesRegex(ValueError,'回放输入'):
                review(root,manifest,self.fixes)
            with patch('tools.dense_probe.WINDOW_SHA',digest(gpx)):
                with self.assertRaisesRegex(ValueError,'普通字段'):
                    review(root,manifest,self.fixes)
                spec['programs']['field.prg']['sha256'] = digest(root/'field.prg')
                manifest.write_text(json.dumps(spec))
                with self.assertRaisesRegex(ValueError,'复用'):
                    review(root,manifest,self.fixes)

    def test_bad_navigation(self):
        first = next(line for line in self.text.splitlines() if line.startswith('NAV25,'))
        for edit in ('',first+'\n'+first,first.replace('40012','0'),first.replace(',48,',',47,'),
                     first.replace('NAV25,1,','NAV25,2,'),first[:-1]+'2'):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                profile_stats(self.text.replace(first,edit,1),self.fixes)
        with self.assertRaises(ValueError):
            profile_stats(self.text.replace(',50012,',',40012,'),self.fixes)

    def test_memory_and_failure(self):
        line = next(line for line in self.text.splitlines() if line.startswith('FR08,'))
        parts = line.split(',')
        parts[8] = str(2**23)
        for changed in (self.text.replace(line,','.join(parts),1),self.text+'ERROR: MAP OFF\n'):
            with self.assertRaises(ValueError):
                profile_stats(changed,self.fixes)

    def test_fit_summary(self):
        package = json.loads(Path('docs/measurements/dense-package.json').read_text())
        self.assertEqual(self.report['field_sha256'],package['programs']['field.prg']['sha256'])
        self.assertNotEqual(self.report['probe_sha256'],self.report['field_sha256'])
        names = ('diagnostic','release','repeat','control')
        self.assertEqual(len({self.report[name]['sha256'] for name in names}),4)
        for name in names:
            run = self.report[name]
            self.assertTrue(run['timing_agrees'])
            self.assertFalse(run['issues'])
            self.assertEqual(run['timer_gps'],len(run['fixes']))
            self.assertEqual(run['prefix']['timer_gps'],sum(t<=COUNT-1 for t,_ in run['fixes']))
            self.assertEqual(self.report[run['compared_to']]['compared_to'],name)
            self.assertFalse(run['operations']['missing'] or run['operations']['extra'])
            self.assertEqual(run['prefix']['wall_s'],COUNT-1)
            self.assertEqual(run['heart_rate']['positive'],0)
