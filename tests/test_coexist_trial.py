import json
from pathlib import Path
from unittest import TestCase

from tools.coexist_trial import EDGE_SHA, FIELDS, SCENARIOS
from tools.long_fit_test import verify_gaps


class CoexistTrial(TestCase):
    def test_programs_and_events(self):
        root = Path('docs/measurements')
        earlier = json.loads((root/'edge/results.json').read_text())
        data = json.loads((root/'coexist.json').read_text())
        self.assertEqual(data['archive'],earlier['archive'])
        self.assertEqual(data['gpx'],EDGE_SHA)
        self.assertEqual(data['map_sha256'],earlier['programs']['field.prg']['sha256'])
        self.assertEqual(data['control_sha256'],earlier['variants']['control'])
        hashes = set()
        for scenario in SCENARIOS:
            runs = data['trials'][scenario]
            for name in FIELDS:
                row = runs[name]
                decoded = row['decoded']
                hashes.add(decoded['sha256'])
                self.assertTrue(decoded['timing_agrees'] and not decoded['issues'])
                self.assertFalse(row['operations']['missing'] or row['operations']['extra'])
                self.assertEqual(decoded['pauses'],int(scenario!='continuous'))
                self.assertEqual(len(decoded['actions']['manual']),int(scenario!='continuous'))
                self.assertTrue(row['lap_check']['distance_m_ok'] and row['lap_check']['timer_s_ok'])
                edges = row['gap_context']['edges']
                self.assertEqual(edges['first_s'],row['fixes'][0][0])
                self.assertEqual(edges['last_s'],row['fixes'][-1][0])
                self.assertEqual(edges['tail_timer_s'],decoded['actions']['stop'][0]-edges['last_s'])
                details = row['gap_context']['details']
                for gap,comparison in zip(details,row['comparison'],strict=True):
                    if comparison['kind']=='shared':
                        other = runs['control' if name=='map' else 'map']
                        self.assertTrue(any(g['kind']=='shared' and
                            g['source_indices']==comparison['source_indices'] and
                            [g['timer_s']]==comparison['other_intervals_s'] for g in other['comparison']))
                    if gap['kind']!='between_fixes':
                        self.assertEqual(comparison['kind'],'unresolved')
                shared = [g['source_indices'] for g in row['comparison'] if g['kind']=='shared']
                if scenario in ('interrupted','repeat'):
                    self.assertEqual(details[0]['loss_overlap_s'],10 if scenario=='interrupted' else 11)
                    if scenario=='interrupted':
                        self.assertEqual(decoded['sha256'],earlier[name]['decoded']['sha256'])
                        self.assertEqual(details[0]['longest_other_s'],2)
                        self.assertEqual(shared,[[66,69],[92,98]])
                else:
                    self.assertFalse(any(g['loss_overlap_s'] for g in details))
                    self.assertEqual(shared,[[92,98],[98,104],[104,110]])
        tail = data['trials']['interrupted']['map']['gap_context']['details'][-1]
        self.assertEqual((tail['kind'],tail['longest_other_s']),('fix_to_stop',6))
        for scenario,tail in [('interrupted',6),('repeat',5)]:
            rows = data['trials'][scenario]
            self.assertEqual(rows['map']['gap_context']['edges']['tail_timer_s'],tail)
            self.assertEqual(rows['control']['gap_context']['edges']['tail_timer_s'],0)
        self.assertEqual(len(hashes),8)

    def test_synthetic_record_loss(self):
        data = json.loads(Path('docs/measurements/long-gaps.json').read_text())
        self.assertEqual(data['source'],'synthetic')
        self.assertEqual(data['matched_actions'],52)
        self.assertEqual(data['recording_seconds']['missing_record_s'],7)
        self.assertEqual(data['recording_seconds']['recorded_without_position_s'],17)
        verify_gaps(data,data['review'])
        data['gap_context']['details'][2]['loss_overlap_s']=14
        with self.assertRaises(ValueError):
            verify_gaps(data,data['review'])
