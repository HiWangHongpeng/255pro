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

    def test_branch_counts(self):
        from tools.return_trial import branch_stats
        log='\n'.join(['NAV25,1,0,0,0,0,0','NAV25,2,0,0,0,1,1',
                      'NAV25,3,0,0,22,0,1','NAV25,4,0,0,29,0,0',
                      'NAV25,5,0,0,29,1,0'])
        r=branch_stats(log)
        self.assertEqual((r['first_reliable'],r['cleared_off']),(3,4))
        self.assertEqual((r['reliable_after'],r['total_after']),(1,2))
        self.assertTrue(r['final_uncertain'])
        self.assertEqual(r['max_progress_m'],29)
        for broken in ('',log.replace('NAV25,4','NAV25,3'),log+'\nNAV25,6,0,0,29,1,1'):
            with self.assertRaises(ValueError):
                branch_stats(broken)

    def test_rejoin_progress_and_fit_are_independent(self):
        from tools.return_trial import branch_stats, fit_match
        root=Path('docs/measurements/rejoin')
        result=json.loads((root/'results.json').read_text())
        for phase,log in [('before',root.parent/'return/profile.csv'),('after',root/'profile.csv')]:
            r=branch_stats(log.read_text())
            self.assertEqual(r,result['branches'][phase])
            if phase=='before':
                self.assertEqual(r['reliable_after'],0)
            else:
                self.assertGreater(r['reliable_after'],0)
                self.assertEqual(r['reliable_after'],r['total_after'])
                self.assertLessEqual(abs(result['branches']['expected_m']-r['final_m']),5)
        self.assertEqual(result['log_sha256'],digest(root/'profile.csv'))
        trace=dict(matched=result['matched'],timer_gps=result['positions'],
                   unresolved=result['fit_match']['unresolved'])
        self.assertEqual(result['fit_match'],fit_match(trace))
        self.assertFalse(fit_match(trace)['ok'])
        self.assertTrue(fit_match(dict(matched=19,timer_gps=20))['ok'])
        self.assertEqual([r['candidates'] for r in trace['unresolved']],[[43,47],[44,46]])

    def test_repeat_clocks_and_original_gate(self):
        from tools.return_trial import branch_stats, diagnose_prompts
        root=Path('docs/measurements/rejoin/repeat')
        data=json.loads((root/'results.json').read_text())
        text=(root/'profile.csv').read_text()
        self.assertEqual(data['log_sha256'],digest(root/'profile.csv'))
        self.assertEqual(data['branches']['after'],branch_stats(text))
        self.assertEqual(data['profile'],profile_stats(text,116))
        self.assertFalse(data['returns']['ok'])
        self.assertTrue(data['clock_prompts']['ok'] and data['fit_match']['ok'])
        self.assertEqual(data['clock_prompts']['direction_frames'],37)
        self.assertEqual(data['branches']['after']['reliable_after'],22)
        self.assertEqual(data['branches']['after']['total_after'],22)
        self.assertFalse(diagnose_prompts('NAV25,1,0,0,0,0,0',[0]*100,True)['ok'])

    def test_clock_shift_does_not_override_sequence_failure(self):
        from tools.return_trial import diagnose_prompts
        reference=[0]*105
        reference[24]=reference[80]=160
        lines=[]
        for i in range(100):
            off=i in (24,78)
            lines.append(f'FIX19,{(i+2*(i>50))*1000},2,1,1')
            lines.append(f'NAV25,{i+1},0,0,0,1,{int(off)}')
            if off:
                lines.append(f'RET31,{i+1},OFF 160m E,1600,0')
        text='\n'.join(lines)
        self.assertFalse(diagnose_prompts(text,reference,False)['ok'])
        by_time=diagnose_prompts(text,reference,True)
        self.assertTrue(by_time['ok'])
        self.assertEqual(by_time['samples'][-1]['center_index'],80)
        self.assertFalse(diagnose_prompts(text.replace('FIX19,81000','FIX19,0'),reference,True)['ok'])
