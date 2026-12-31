import json
from types import SimpleNamespace as Row
from unittest import TestCase

from tools.activity_fit import heart_summary
from tools.fit_crosscheck import check_summary_fields
from tools.summary_trial import ROOT, TIMES, bounds, plan


class HeartSummary(TestCase):
    def test_zero_and_invalid(self):
        stats = heart_summary(Row(avg_heart_rate=0,max_heart_rate=255),[Row()],
                              [Row(heart_rate=v) for v in (None,0,255)])
        self.assertFalse(stats['summary_only'])
        self.assertEqual(stats['positive_records'],0)
        self.assertIsNone(stats['record_max'])
        self.assertIsNone(stats['session_max'])

    def test_summary_without_samples(self):
        self.assertTrue(heart_summary(Row(avg_heart_rate=65),[],[])['summary_only'])
        stats = heart_summary(Row(),[Row(max_heart_rate=1,avg_heart_rate=1),Row()],[])
        self.assertEqual(stats['laps_with_hr'],1)
        self.assertTrue(stats['summary_only'])

    def test_record_max_independent_of_session(self):
        stats = heart_summary(Row(max_heart_rate=192),[],[Row(heart_rate=v) for v in (90,0,150,120)])
        self.assertEqual(stats['positive_records'],3)
        self.assertEqual(stats['record_max'],150)
        self.assertFalse(stats['summary_only'])

    def test_crosscheck_semicircles_and_hr(self):
        m = Row(name='lap',avg_heart_rate=80,max_heart_rate=None,nec_lat=45,
                nec_long=None,swc_lat=None,swc_long=None)
        raw = dict(avg_heart_rate=80,nec_lat=2**29)
        check_summary_fields({'lap_mesgs':[raw]},[m])
        for key in raw:
            with self.assertRaisesRegex(ValueError,key):
                check_summary_fields({'lap_mesgs':[{**raw,key:raw[key]+1}]},[m])


class LapSummary(TestCase):
    def test_union_not_just_first_or_last(self):
        def box(a,b,c,d):
            return Row(nec_lat=a,nec_long=b,swc_lat=c,swc_long=d)
        laps = [box(42,116,40,115),box(41,117,39,116)]
        s = box(42,117,39,115)
        self.assertEqual(bounds(s,laps),dict(first=False,union=True))
        self.assertFalse(bounds(laps[0],laps)['union'])
        laps[0].swc_lat = None
        self.assertIsNone(bounds(s,laps)['union'])

    def test_schedule(self):
        self.assertEqual(list(plan('none')),['start','play','stop','save'])
        self.assertEqual(plan('far')['lap'],46000)
        self.assertEqual(plan('both'),dict(start=-400,play=0,lap=13000,lap2=46000,stop=78000,save=78400))

    def test_published_sessions(self):
        hashes = set()
        for trial in ('first','second'):
            rows = json.loads((ROOT/'summary'/trial/'report.json').read_text())['results']
            self.assertEqual(len(rows),8)
            for name,data in rows.items():
                mode = name.split('-')[1]
                hashes.add(data['decoded']['sha256'])
                self.assertTrue(data['decoded']['timing_agrees'])
                self.assertEqual(data['decoded']['issues'],[])
                self.assertEqual(len(data['decoded']['actions']['manual']),len(TIMES[mode]))
                self.assertEqual(len(data['lap_inputs']),len(TIMES[mode])+1)
                self.assertTrue(data['bounds']['union'])
                self.assertTrue(data['time_matches_last'])
                self.assertTrue(data['lap_check']['distance_m_ok'])
                self.assertTrue(data['lap_check']['timer_s_ok'])
                if mode=='none':
                    self.assertEqual(data['finish']['lap_to_session_m'],0)
                else:
                    self.assertEqual(data['finish']['first_lap_to_session_m'],0)
                    self.assertGreater(data['end_trace']['positions'],0)
                self.assertEqual(data['summary_input'],data['lap_inputs'][0])
                self.assertEqual(data['finish']['lap_to_session_m']>100,mode!='none')
                self.assertEqual(data['heart']['positive_records'],0)
                self.assertEqual(data['memory']['samples'],312)
        self.assertEqual(len(hashes),16)
