from types import SimpleNamespace
import unittest

from tools.activity_fit import event_timeline, lap_summary
from tools.outdoor import compare_actions
from tools.fit_crosscheck import check_timing


def lap(idx, a, b, trigger, seconds):
    return SimpleNamespace(message_index=idx,start_time=a*1000,timestamp=b*1000,
                           total_timer_time=seconds,total_elapsed_time=b-a,
                           total_distance=300,lap_trigger=trigger)


class Timeline(unittest.TestCase):
    def setUp(self):
        self.windows = [(10000,30000),(40000,90000)]
        self.laps = [lap(0,10,50,2,30),lap(1,50,70,0,20),lap(2,70,90,7,20)]

    def timeline(self):
        return event_timeline(self.laps,self.windows)

    def test_pause(self):
        result = self.timeline()
        self.assertFalse(result['issues'])
        self.assertEqual(result['intervals'][0]['timer_window_s'],30)
        self.assertEqual([r['at_s'] for r in result['actions']],[20,30,40,60,80])
        self.laps[1].message_index = 0x8001
        self.laps[1].start_time += 1000
        self.assertFalse(self.timeline()['issues'])

    def test_cancelling_errors(self):
        self.laps[0].total_timer_time -= 6
        self.laps[1].total_timer_time += 6
        summary = lap_summary(self.laps,SimpleNamespace(num_laps=3,total_timer_time=70,total_distance=900))
        self.assertTrue(summary['timer_s_ok'])
        self.assertEqual(sum('与事件不符' in s for s in self.timeline()['issues']),2)

    def test_duplicate_and_missing(self):
        for attr,value in [('message_index',0),('message_index',None),('start_time',46000),
                           ('start_time',None),('timestamp',None),('total_timer_time',None),
                           ('total_elapsed_time',float('nan')),('lap_trigger',7)]:
            with self.subTest(attr=attr,value=value):
                self.laps[1] = lap(1,50,70,0,20)
                setattr(self.laps[1],attr,value)
                self.assertTrue(self.timeline()['issues'])
        self.laps.pop()
        self.assertTrue(any('停止' in s for s in self.timeline()['issues']))

    def test_paused_trigger(self):
        self.laps[0].timestamp=35000
        self.assertTrue(any('区间外' in s for s in self.timeline()['issues']))

    def test_observation(self):
        a = self.timeline()['actions']
        rows = [dict(kind=m['kind'],at_s=str(m['at_s']+2)) for m in a]
        result = compare_actions(rows,a)
        self.assertEqual(len(result['matched']),5)
        self.assertFalse(result['missing'] or result['extra'])
        # 现场两次手动圈不能共用一条 FIT 消息。
        rows.insert(3,dict(kind='manual',at_s='59'))
        result = compare_actions(rows,a)
        self.assertEqual(len(result['missing']),1)
        self.assertFalse(result['extra'])
        rows.pop(2)
        self.assertEqual(compare_actions(rows,a)['extra'],[dict(kind='distance',fit_s=40)])

    def test_invalid_events(self):
        for kinds in ([],['resume','stop'],['pause','stop'],['manual'],['stop','stop'],['other','stop']):
            with self.assertRaises(ValueError):
                compare_actions([dict(kind=k,at_s=i) for i,k in enumerate(kinds)],[])
        for t in (None,-1, 'nan','inf',5):
            with self.assertRaises(ValueError):
                compare_actions([dict(kind='manual',at_s=t),dict(kind='stop',at_s=4)],[])

    def test_decode_mismatch(self):
        fit = SimpleNamespace(name='event',timestamp=631065601000,event=0,event_type=4)
        raw = dict(event_mesgs=[dict(timestamp=1,event=0,event_type=4)])
        check_timing(raw,[fit])
        for name in ('timestamp','event','event_type'):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError,name):
                check_timing(dict(event_mesgs=[{**raw['event_mesgs'][0],name:5}]),[fit])
        with self.assertRaisesRegex(ValueError,'条数'):
            check_timing({},[fit])

    def test_evidence(self):
        from pathlib import Path
        import json
        folder = Path(__file__).resolve().parents[1]/'docs/measurements'
        timing = json.loads((folder/'fit-timing.json').read_text())
        self.assertEqual(len({r['sha256'] for r in timing}),21)
        self.assertEqual([sum(r[k] for r in timing) for k in ('records','laps','timer_events','pauses')],
                         [2210,265,70,14])
        for row in timing:
            self.assertTrue(row['timing_agrees'])
            self.assertFalse(row['issues'])
            self.assertEqual(row['timer_events'],2*(row['pauses']+1))
            actions = row['actions']
            self.assertEqual(len(actions['pause']),row['pauses'])
            self.assertEqual(len(actions['resume']),row['pauses'])
        for old in json.loads((folder/'heart-fit.json').read_text()).values():
            entry = next(r for r in timing if r['sha256']==old['activity_sha256'])
            self.assertEqual(entry['actions']['pause'],[50])
            self.assertEqual(entry['actions']['resume'],[60])
            self.assertEqual(entry['actions']['stop'],[394])
