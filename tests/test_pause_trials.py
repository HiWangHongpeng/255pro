import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from tools import pause_trials as trials


class PauseTrials(unittest.TestCase):
    def test_input(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            src = folder/'route.gpx'
            pts = [f'<trkpt lat="{i/3000}" lon="0"><ele>{i}</ele></trkpt>' for i in range(1500)]
            src.write_text('<gpx>'+''.join(pts)+'</gpx>')
            with self.assertRaises(ValueError):
                trials.generate(folder)
            with patch.object(trials,'SAMPLE',hashlib.sha256(src.read_bytes()).hexdigest()):
                jumps = trials.generate(folder)
            self.assertEqual(jumps['smooth'],3)
            self.assertGreater(jumps['mile'],1609)
            lines = []
            for name in jumps:
                line = ET.parse(folder/f'pause-{name}.gpx').findall('.//{*}trkpt')
                self.assertEqual(len(line),61)
                self.assertEqual(line[18].findtext('{*}time'),'2025-01-01T00:00:18Z')
                lines.append([pt.get('lat') for pt in line])
            self.assertEqual(len({tuple(line[:18]) for line in lines}),1)
            self.assertEqual(len({line[18] for line in lines}),3)

    def test_pause(self):
        actions = dict(pause=[13],resume=[23],manual=[],stop=[41])
        self.assertTrue(trials.in_window(actions,12,40.5))
        for change in [dict(pause=[],resume=[]),dict(pause=[9]),dict(resume=[26]),dict(pause=[12,13])]:
            self.assertFalse(trials.in_window(actions|change,12,40))
        for change,time in [(dict(stop=[94]),94),({},94),(dict(stop=[]),40),(dict(manual=[8]),40)]:
            with self.assertRaises(ValueError):
                trials.in_window(actions|change,12,time)

    def test_duplicate_fit(self):
        with patch.object(trials,'review',return_value={'sha256':'same'}):
            with self.assertRaises(ValueError):
                trials.summarize(Path('.'),{'same':('a.gpx',12)},Path('.'))

    def test_simulator_archive(self):
        data = json.loads(Path('docs/measurements/pause-trials.json').read_text())
        self.assertEqual(set(data),set(trials.TRIALS)|{'stress'})
        self.assertEqual(data['before']['input']['sha256'],data['during']['input']['sha256'])
        seen = set()
        for name,case in data.items():
            for field in ('map','timer'):
                row = case[field]
                self.assertTrue(row['timing_agrees'])
                self.assertNotIn(row['sha256'],seen)
                seen.add(row['sha256'])
                self.assertAlmostEqual(row['elapsed_s']-row['timer_s'],row['paused_s'],places=3)
                self.assertEqual(row['pause_pair_in_window'],
                                 trials.in_window(row['actions'],case['input']['pause_s'],row['elapsed_s']))
                self.assertEqual(row['gps_samples'],row['replay']['compared']+row['replay']['outside'])
                if name in ('before','during','short','smooth'):
                    self.assertEqual(row['timer_events'],4)
                    self.assertEqual(len(row['actions']['distance']),int(name=='before'))
                    self.assertEqual(row['replay']['over_30m'],0)
                else:
                    self.assertEqual(row['timer_events'],2)
                    self.assertEqual(row['paused_s'],0)
                    self.assertEqual(row['ordinal']['samples'],40)
                    self.assertLess(row['ordinal']['max_m'],0.02)
                    self.assertEqual(set(row['ordinal']['offsets_s']),{0,1})

    def test_paired_gaps(self):
        data = json.loads(Path('docs/measurements/pause-trials.json').read_text())
        for field,total in [('map',8),('timer',7)]:
            gaps = [row for case in data.values() for row in case['gaps'][field]]
            self.assertEqual(len(gaps),total)
            self.assertEqual(sum(row['kind']=='shared' for row in gaps),6)
            self.assertEqual(data['smooth']['gaps'][field][-1]['kind'],'unresolved')
            self.assertEqual(data['stress']['gaps'][field],[])
        split = data['before']['gaps']['map'][-1]
        self.assertEqual(split,dict(source_indices=[19,25],timer_s=6,kind='split',
                                   other_inside=[20],other_intervals_s=[1,5]))

    def test_continuous(self):
        actions = dict(pause=[],resume=[],manual=[],stop=[40])
        self.assertTrue(trials.in_window(actions,None,40))
        self.assertFalse(trials.in_window(actions|dict(pause=[24],resume=[35]),None,40))
        self.assertFalse(trials.in_window(actions,24,40))

    def test_repeat_archive(self):
        data = json.loads(Path('docs/measurements/pause-recheck.json').read_text())
        first = json.loads(Path('docs/measurements/pause-trials.json').read_text())['before']
        self.assertEqual(data['gpx_sha256'],first['input']['sha256'])
        hashes = set()
        for name,pair in data['runs'].items():
            for kind in ('map','timer'):
                row = pair[kind]
                hashes.add(row['sha256'])
                self.assertEqual(row['matched'],len(row['fixes']))
                self.assertTrue(row['timing_agrees'])
                if name=='before':
                    self.assertEqual(row['sha256'],first[kind]['sha256'])
                if name=='continuous':
                    self.assertTrue(row['continuous_as_planned'])
                else:
                    self.assertTrue(row['pause_pair_in_window'])
        self.assertEqual(len(hashes),6)
