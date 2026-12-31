import json
from itertools import product
from pathlib import Path
from unittest import TestCase

import numpy as np

from bundle import digest
from tools.edge_trial import EDGE_SHA, profile_stats
from tools.offset_trial import (BEND_SHA, audit_positions, correspondence, failures, fit_order,
                                ordered_candidates, read_frames, recorded_without_callback)


class OffsetTrial(TestCase):
    def test_order_against_all_paths(self):
        options = [[i for i in range(3) if mask & (1 << i)] for mask in range(8)]
        for rows in product(options, repeat=3):
            valid = [p for p in product(*rows) if p[0] <= p[1] <= p[2]]
            expected = [sorted(set(col)) for col in zip(*valid)] if valid else None
            self.assertEqual(ordered_candidates(rows), expected)

    def test_turn_cannot_invent_unique_fit(self):
        rows = [dict(elapsed_s=t, candidates=c)
                for t, c in [(42, [41]), (45, [43, 47]), (47, [44, 46]), (51, [49])]]
        audit = fit_order(dict(timer_gps=4, candidate_rows=rows))
        self.assertEqual((audit['unique'], audit['ordered_unique']), (2, 3))
        self.assertEqual(audit['ambiguous'][0]['ordered'], [43])
        self.assertEqual(audit['ambiguous'][1]['ordered'], [44, 46])
        self.assertEqual(rows[1]['candidates'], [43, 47])
        with self.assertRaises(ValueError):
            fit_order(dict(timer_gps=5, candidate_rows=rows))

    def test_no_matching_order(self):
        for rows in ([[1], [], [1, 2]], [[1, 2], [0]]):
            result = correspondence(rows)
            self.assertFalse(result['possible_order'])
            self.assertNotIn('ordered_unique', result)

    def setUp(self):
        self.route = np.array([[0., 0.], [100., 0.]])
        self.planned = np.array([[-160., 0.], [-180., 0.], [-200., 0.], [-280., 0.]])
        self.log = ('FIX19,100,2,1,1\nNAV25,1,5,1,0,1,1\nRET31,1,OFF 160m E,1600,0\n'
                    'XY33,1,-1600,0\nFIX19,3100,2,1,1\nNAV25,2,5,1,0,1,1\n'
                    'RET31,2,OFF ROUTE,-,-\nXY33,2,-2800,0\n')

    def test_position_independent_of_prompt_and_sequence(self):
        mapping, prompts = audit_positions(self.log, self.route, self.planned)
        self.assertEqual(mapping['absent_indices'], [1, 2])
        self.assertEqual(mapping['ordinal_outside_one'][0]['candidates'], [3])
        self.assertEqual((prompts['visible'], prompts['hidden']), (1, 1))
        with self.assertRaises(ValueError):
            audit_positions(self.log.replace('160m E,1600', '180m E,1800'), self.route, self.planned)
        with self.assertRaises(ValueError):
            audit_positions(self.log.replace('-2800', '-2000'), self.route, self.planned)
        late = self.log.replace('3100', '6101')
        self.assertEqual(audit_positions(late, self.route, self.planned)[0]['no_match'], [2])

    def test_log_integrity(self):
        for log in (self.log.replace('XY33,1', 'XY33,2'), self.log+'XY33,2,-2800,0',
                    self.log.replace('RET31,1', 'OTHER,1'), self.log.replace('XY33', 'OTHER')):
            with self.assertRaises(ValueError):
                read_frames(log)

    def test_extra_checks_do_not_substitute_for_failures(self):
        result = dict(fit_match=dict(ok=False), returns=dict(ok=False), clock_prompts=dict(ok=True),
                      callbacks=dict(possible_order=True), fit_order=dict(possible_order=True),
                      profile=dict(within_memory=True, enough_samples=True, callback=dict(p95_ms=50)))
        self.assertEqual(failures(result), ['fit_match', 'returns'])
        result['callbacks']['possible_order'] = False
        self.assertIn('callbacks', failures(result))

    def test_fit_only_requires_unique_source(self):
        trace = dict(candidate_rows=[dict(elapsed_s=i, candidates=c) for i, c in
                                     enumerate([[0], [1, 3], [], [2], [5]])])
        self.assertEqual(recorded_without_callback(trace, dict(absent_indices=[1, 2, 3])),
                         [dict(elapsed_s=3, source_index=2)])

    def test_simulator_evidence(self):
        root = Path('docs/measurements/offsets')
        for group, expected in [('same', EDGE_SHA), ('bend', BEND_SHA)]:
            log = root/group/'profile.csv'
            data = json.loads((root/group/'results.json').read_text())
            self.assertEqual(data['input_sha256'], expected)
            self.assertEqual(data['log_sha256'], digest(log))
            frames = read_frames(log.read_text())
            self.assertEqual(data['profile'], profile_stats(log.read_text(), len(frames)))
            self.assertEqual(data['callbacks']['total'], len(frames))
            checks = data['direct']['checks']
            self.assertEqual([(c['seq'], c['label']) for c in checks],
                             [(f['seq'], f['RET31'][0]) for f in frames if f['off']])
            self.assertLessEqual(data['direct']['max_error_m'], 1)
            self.assertEqual(data['fit_match']['ok'], data['fit_order']['unique'] >=
                             data['fit_order']['total'] * .95)

    def test_hidden_direction_uses_actual_position(self):
        data = json.loads(Path('docs/measurements/offsets/same/results.json').read_text())
        row, = [v for v in data['direct']['checks'] if v['seq'] == 60]
        self.assertEqual(row['label'], 'OFF ROUTE')
        self.assertGreater(row['reference_m'], 251)
        for name in ('returns', 'clock_prompts'):
            self.assertFalse(data[name]['ok'])
            self.assertIn('输入索引 59', data[name]['issue'])
        self.assertEqual([v['source_index'] for v in data['fit_only']], [23, 26, 110, 120])
