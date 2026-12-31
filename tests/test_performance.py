import unittest
from resource_index import lookup
from tools.field_stats import summarize


class PerformanceTests(unittest.TestCase):
    def test_lookup(self):
        src = lookup('nav',[(i,str(i+100)) for i in range(-30,70)])
        self.assertIn('navPart96',src)
        self.assertIn('key<=17',src)
        self.assertIn('key==-30)',src)
        with self.assertRaises(ValueError):
            lookup('nav',[(0,'one'),(0,'two')])

    def test_metrics(self):
        log = '\n'.join(f'FR08,{i*1000},{i},{i},0,1,1,25,120000,130000,128496,258496,0,1'
                        for i in range(1,21))
        result = summarize(log,20)
        self.assertEqual(result['callback']['p95_ms'],19)
        self.assertEqual(result['max_fix_gap_ms'],999)
        self.assertEqual(result['fix_gaps_over_5s'],0)
        late = log.replace('FR08,20000,','FR08,25000,')
        self.assertEqual(summarize(late,20)['fix_gaps_over_5s'],1)
        self.assertEqual(result['used_max_bytes'],130000)
        self.assertTrue(result['within_memory'])
        for broken in (log+'\nEncountered an app crash.',log.replace('258496','8384568'),
                       log.replace('258496,0','258496,1'),log.split('\n',1)[1]):
            with self.assertRaises(ValueError):
                summarize(broken,20)


class PowerTests(unittest.TestCase):
    def sample(self,rid,mode,duration=3600,drop=5):
        from tools.power import COLUMNS
        values = [rid,'unit-A','v1','same','A',mode,duration,0 if mode=='stock' else duration*.8,
                  100,100-drop,50,21,'clear']
        return dict(zip(COLUMNS,map(str,values)))

    def test_weighted_difference(self):
        from tools.power import analyze
        rows = [self.sample(1,'stock'),self.sample(2,'field',7200,13),
                self.sample(3,'field',3600,6.5),self.sample(4,'stock'),
                self.sample(5,'long',36000,80)]
        result = analyze(rows)
        self.assertEqual(result['extra_pph'],1.5)
        self.assertTrue(result['within_1_5'] and result['reversed_pairs'])
        self.assertTrue(result['long_runs'][0]['end_20pct'])
        rows[2]['end_pct']='93'
        self.assertFalse(analyze(rows)['within_1_5'])

    def test_no_pooling(self):
        from tools.power import analyze
        result = analyze([self.sample(i,'long',18000,40) for i in range(2)])
        self.assertIsNone(result['extra_pph'])
        self.assertFalse(any(row['timer_10h'] for row in result['long_runs']))
        with self.assertRaises(ValueError):
            analyze([self.sample(1,'field',3599)])
        with self.assertRaises(ValueError):
            analyze([self.sample(1,'field'),self.sample(1,'stock')])
        with self.assertRaises(ValueError):
            analyze([])


class ActivityTests(unittest.TestCase):
    def test_exclude_paused_positions(self):
        from tools.activity_fit import timer_windows, coverage
        windows = timer_windows([(0,0),(5000,4),(20000,0),(30000,1)])
        result = coverage([1000,4000,12000,22000,23000],windows)
        self.assertEqual(result,dict(timer_gps=4,max_gap_s=7.0,over_5s=1))

    def test_missing_events(self):
        from tools.activity_fit import timer_windows, coverage
        for bad in ([],[(0,0)],[(0,0),(5,0)],[(0,0),(5,4),(4,0),(8,1)]):
            with self.assertRaises(ValueError):
                timer_windows(bad)
        with self.assertRaises(ValueError):
            coverage([1000,0],[(0,10000)])


class RecordedProbeTests(unittest.TestCase):
    def test_ordinary_budget(self):
        from pathlib import Path
        folder = Path(__file__).resolve().parents[1]/'docs'/'measurements'
        for name,count in [('baseline',95),('indexed',95),('recovery',186),('mile',401)]:
            text = (folder/(name+'.csv')).read_text()
            result = summarize(text,count)
            self.assertTrue(result['lost_after'])
            self.assertEqual(result['enough_samples'],count>=100)
            self.assertEqual(result['recoveries'],int(name=='recovery'))
            self.assertTrue(result['within_memory'])
            self.assertLessEqual(result['callback']['p95_ms'],2000)
            with self.assertRaises(ValueError):
                summarize(text,96)

    def test_slow_replay(self):
        from pathlib import Path
        folder = Path(__file__).resolve().parents[1]/'docs'/'measurements'
        result = summarize((folder/'slow.csv').read_text(),196)
        self.assertEqual(result['fix_gaps_over_5s'],0)
        self.assertTrue(result['within_memory'])
        self.assertLessEqual(result['callback']['p95_ms'],2000)
