import json
from pathlib import Path
from unittest import TestCase

import numpy as np

from bundle import digest
from tools.edge_trial import EDGE_SHA, SAMPLE, profile_stats
from tools.nav_trials import OFFSETS, return_distances
from tools.return_trial import check_prompt, review_prompts


class ReturnTrial(TestCase):
    def test_closer_branch(self):
        route=np.array([[0.,0.],[1000.,0.],[1000.,400.],[0.,400.]])
        sites=[[0,500,500,0,0,1]]
        values,=return_distances(route,sites)
        np.testing.assert_allclose(values,[min(d,abs(400-d)) for d in OFFSETS])
        self.assertEqual(values[OFFSETS.index(250)],150)

    def test_prompt_bounds_and_direction(self):
        for d in [0,25,251,350]:
            self.assertIsNone(check_prompt('OFF ROUTE','-','-',d))
        for d in [26,79,80,250]:
            self.assertEqual(check_prompt(f'OFF {d}m E',10*d,0,d),0)
        for args in [('OFF ROUTE','-','-',200),('OFF 200m W',2000,0,200),
                     ('OFF 200m E',-2000,0,200),('OFF 250m E',2500,0,251),
                     ('OFF 150m E',1800,0,150),('OFF 125m E',1500,0,150)]:
            with self.assertRaises(ValueError):
                check_prompt(*args)

    def test_duplicate_and_shifted(self):
        reference=[0]*100
        lines=[]
        for n in range(1,101):
            off=n in (28,29,73)
            lines.append(f'NAV25,{n},0,0,0,1,{int(off)}')
            if off:
                lines.append(f'RET31,{n},OFF 160m E,1600,0')
        reference[27]=reference[72]=160
        text='\n'.join(lines)
        report=review_prompts(text,reference)
        self.assertEqual(report['shifted'],1)
        self.assertEqual([r['source_index'] for r in report['samples']],[27,27,72])
        for bad in [text.replace('RET31,29','RET31,28'),text.replace('RET31,29','missing'),
                    text.replace('OFF 160m E','OFF 160m W')]:
            with self.assertRaises(ValueError):
                review_prompts(bad,reference)
        reference[28]=160
        with self.assertRaisesRegex(ValueError,'唯一'):
            review_prompts(text,reference)

    def test_logged_trial(self):
        root=Path('docs/measurements/return')
        saved=json.loads((root/'results.json').read_text())
        package=json.loads((root/'build.json').read_text())
        self.assertEqual(package['gpx'],SAMPLE)
        self.assertEqual(saved['input_sha256'],EDGE_SHA)
        self.assertEqual(saved['route_sha256'],SAMPLE)
        self.assertNotIn(package['probe_sha256'],[p['sha256'] for p in package['programs'].values()])
        self.assertEqual(saved['log_sha256'],digest(root/'profile.csv'))
        stats=profile_stats((root/'profile.csv').read_text(),121)
        self.assertEqual(stats,saved['profile'])
        self.assertTrue(stats['within_memory'])
        self.assertLessEqual(stats['callback']['p95_ms'],2000)
        rows=saved['returns']['samples']
        self.assertEqual(len(rows),38)
        self.assertEqual(max(r['error_m'] for r in rows),saved['returns']['max_error_m'])
        self.assertEqual(sum(r['seq']!=r['source_index']+1 for r in rows),19)
        self.assertEqual([g['timer_s'] for g in saved['gaps']],[6,6,6,7])
        self.assertFalse(saved['decoded']['issues'])
        self.assertEqual(saved['decoded']['actions']['manual'],[60])
