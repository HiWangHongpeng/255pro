from unittest import TestCase

from tools.lap_clock import compare_laps, split_laps
from tools.lap_clock_report import render
from tools.lap_clock_trial import PLAN, observations, windows
from tools.outdoor import compare_clocks


def activity():
    observed = [dict(kind=k,at_s=t) for k,t in [
        ('distance',5),('pause',6),('resume',12),('pause',15),
        ('resume',21),('manual',24),('pause',28),('resume',34),('stop',39)]]
    events = [dict(row) for row in observed]
    events[1]['at_s'] += 1
    events[3]['at_s'] += 1
    fit = dict(timeline=dict(actions=events,issues=[]),
               duration_sources=dict(issues=[],lap_pauses_ms=[0,10000,6250]),
               lap_check=dict(ordered=True,count_ok=True,timer_s_ok=True),
               elapsed_s=39,timer_s=22.75)
    return observed,fit


class LapClock(TestCase):
    def test_lap_time_is_not_divided_between_pauses(self):
        obs,fit = activity()
        ops,clock = compare_clocks(obs,fit)
        data = compare_laps(obs,fit,ops)
        self.assertEqual([r['count'] for r in data['laps']],[0,2,1])
        self.assertEqual([r['shortfall_s'] for r in data['laps']],[0,2,-.25])
        self.assertEqual(data['laps'][-1]['events_s'],6)
        self.assertEqual(data['laps'][-1]['lap_s'],6.25)
        self.assertEqual(data['shortfall_s'],1.75)
        self.assertEqual(data['shortfall_s'],clock['summary_minus_observed']['timer_s'])
        page = render(dict(clock_check=clock,lap_clock=data,issues=[]))
        self.assertIn('+1.750',page)
        self.assertIn('-0.250',page)

    def test_ambiguous_times_and_unmatched_actions(self):
        obs,fit = activity()
        for key in ('missing','extra','order_conflicts'):
            self.assertFalse(compare_laps(obs,fit,{key:[{}]})['laps'])
        fit['timeline']['actions'][0]['at_s']=7
        ops,_ = compare_clocks(obs,fit)
        self.assertFalse(ops['missing'] or ops['extra'])
        self.assertFalse(compare_laps(obs,fit,ops)['laps'])

    def test_bad_totals_or_boundaries(self):
        obs,fit = activity()
        ops,_ = compare_clocks(obs,fit)
        for key in ('count_ok','ordered','timer_s_ok'):
            fit['lap_check'][key] = False
            self.assertFalse(compare_laps(obs,fit,ops)['laps'])
            fit['lap_check'][key] = True
        fit['duration_sources']['issues'].append('不一致')
        self.assertFalse(compare_laps(obs,fit,ops)['laps'])
        fit['duration_sources']['issues'].clear()
        fit['duration_sources']['lap_pauses_ms'].pop()
        self.assertFalse(compare_laps(obs,fit,ops)['laps'])
        self.assertIsNone(split_laps(obs[:-1]))
        self.assertIsNone(split_laps(obs+[dict(kind='stop',at_s=40)]))

    def test_schedule(self):
        obs = observations(PLAN)
        self.assertEqual(len(obs),26)
        self.assertEqual(obs[-1]['at_s'],140.4)
        laps = split_laps(obs)
        self.assertEqual(len(laps),10)
        self.assertEqual([round(sum(b-a for a,b in lap['pauses']),3) for lap in laps],
                         [0,6,6,6.5,5.5,5.5,6.5,6,6,0])

    def test_sampling_bounds_with_jitter(self):
        result = windows([0,1,1,0,1,0],[125,380,602,920,1100,1340])
        self.assertEqual(result[0]['min_ms'],222)
        self.assertEqual(result[0]['max_ms'],795)
        self.assertEqual(result[1]['min_ms'],0)
        self.assertEqual(result[1]['entry_ms'],[920,1100])
        with self.assertRaises(ValueError):
            windows([1,0],[0,250])

    def test_missing_input_and_escaping(self):
        page = render(dict(issues=['<b>错误</b>']))
        self.assertIn('&lt;b&gt;',page)
        self.assertIn('缺少',page)

    def test_ten_lap_replay(self):
        import json
        from pathlib import Path

        data = json.loads(Path('docs/measurements/lap-clock/report.json').read_text())
        self.assertEqual(len(data['issues']),7)
        for name,delta in [('laps-map',8.431),('laps-control',7.554)]:
            group = data['runs'][name]
            self.assertTrue(group['fit']['crc'])
            self.assertEqual(len(group['operations']['matched']),26)
            self.assertEqual(group['duration_sources']['lap_sum_minus_session_ms'],0)
            self.assertEqual(group['clocks']['summary_minus_observed']['timer_s'],delta)
            self.assertEqual(group['clocks']['outside_tolerance'],['paused_s','timer_s'])
            self.assertEqual(group['finish']['first_lap_to_session_m'],0)
            self.assertGreater(group['finish']['lap_to_session_m'],400)
            fit = dict(group,**group['clocks']['summary'])
            obs = observations(group['actions_ms'])
            ops,clock = compare_clocks(obs,fit)
            self.assertEqual(clock,group['clocks'])
            self.assertEqual(compare_laps(obs,fit,ops),group['lap_clock'])
            rows = group['lap_clock']['laps']
            self.assertEqual(len(rows),10)
            self.assertTrue(all(r['shortfall_s']>0 for r in rows[1:-1]))
            self.assertEqual(rows[0]['shortfall_s'],0)
            self.assertEqual(rows[-1]['shortfall_s'],0)
        group = data['runs']['laps-map']
        spans = group['screen']['paused']
        self.assertEqual(len(spans),8)
        for span,row in zip(spans,group['lap_clock']['laps'][1:-1],strict=True):
            self.assertTrue(span['min_ms'] <= row['lap_s']*1000 <= span['max_ms'])
            self.assertGreater(row['observed_s']*1000,span['max_ms'])
        self.assertIn('查看地图 PAUSED',render(data))
