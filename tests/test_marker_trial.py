import json
from pathlib import Path
import tempfile
import unittest

from tools.activity_fit import distance_m, reference_points
from tools.marker_trial import ROOT, markers


class MarkerTrial(unittest.TestCase):
    folder = ROOT/'markers'
    source = ROOT/'timing'/'map.gpx'

    def test_saved_references(self):
        track = reference_points(self.source)
        for name, index in [('markers', 200), ('buffer', 205)]:
            path = self.folder/(name+'.gpx')
            self.assertEqual(markers(self.source, index)+'\n', path.read_text())
            self.assertEqual(reference_points(path), [track[0], track[index]])
        report = json.loads((self.folder/'report.json').read_text())
        self.assertEqual(round(distance_m(track[200], track[-1]), 3), report['shift_m'])

    def test_reject_other_inputs(self):
        with self.assertRaises(ValueError):
            markers(self.source, 199)
        with self.assertRaises(ValueError):
            markers(self.folder/'markers.gpx', 200)

    def test_invalid_gpx(self):
        point = '<trkpt lat="37" lon="110"/>'
        with tempfile.TemporaryDirectory() as d:
            file = Path(d)/'test.gpx'
            for item in ['<trkpt/>', '<trkpt lat="91" lon="30"/>', '<trkpt lat="0" lon="nan"/>',
                         '<trkpt lat="" lon="0"/>', '</trkseg><trkseg>', '<']:
                file.write_text(f'<gpx><trkseg>{point}{item}{point}</trkseg></gpx>')
                with self.subTest(item=item), self.assertRaises(ValueError):
                    reference_points(file)

    def test_saved_measurements(self):
        report = json.loads((self.folder/'report.json').read_text())
        for source in ('west51', 'timing'):
            original = json.loads((ROOT/source/'report.json').read_text())
            for version in ('control', 'map'):
                data = report[source][version]
                row = original[version]
                self.assertEqual(data['sha256'], row['decoded']['sha256'])
                self.assertEqual(data['record_s'], row['fixes'][-1][1])
                self.assertEqual(data['lap_s'], row['lap_inputs'][-1])
                self.assertEqual(data['session_s'], row['summary_input'])
                self.assertTrue(data['markers']['ends_ok'])
                self.assertFalse(data['markers']['exceeded']['lap_to_marker_m'])
                self.assertEqual(data['markers']['session_m'], 458.14)
                self.assertTrue(data['markers']['exceeded']['session_to_marker_m'])
                changed = source=='timing' and version=='map'
                self.assertEqual(data['buffer']['ends_ok'], not changed)
                self.assertEqual(data['buffer']['exceeded']['lap_to_marker_m'], changed)
