import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from tools import visibility
from tools.lap_clock_report import visibility_block
from tools.outdoor import read_observations


class Visibility(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)/'field01.fit'
        self.csv = self.path.with_suffix('.events.csv')
        self.backup = self.path.with_suffix('.observer.json')
        self.csv.write_text('kind,at_s\npause,5\nresume,15\nstop,20\n')
        self.log = dict(version=2,run_id='field01',state='saved',warnings=[],undo=[],
                        initial='shown',events=[dict(kind=k,ms=v) for k,v in [
                            ('start',0),('pause',5000),('away',6000),('unknown',7000),
                            ('resume',15000),('shown',17000),('stop',20000),('save',23000)]])
        self.fit = dict(timer_segments=[dict(start_s=0,end_s=5),dict(start_s=15,end_s=20)])

    def read(self,**changes):
        self.backup.write_text(json.dumps(dict(self.log,**changes)))
        return read_observations(self.path)

    def check(self,mode='long',duration=8):
        rows,observer = self.read()
        self.assertFalse(observer['issues'])
        return visibility.compare(observer,rows,self.fit,dict(mode=mode,map_s=duration))

    def test_exact_and_one_ms(self):
        report = self.check()
        self.assertEqual(report['observer'],report['fit'])
        self.assertEqual(report['observer'],dict(shown_s=8,away_s=0,unknown_s=2,
                         timer_s=10,after_stop_s=0,min_fraction=.8,max_fraction=1,threshold='at_least'))
        self.assertFalse(report['issues'])
        self.log['events'][5]['ms'] += 1
        report = self.check()
        self.assertTrue(report['issues'])
        self.assertEqual(report['fit']['threshold'],'unconfirmed')
        self.log['events'].pop(3)
        self.assertEqual(self.check()['fit']['threshold'],'below')

    def test_independent_clocks_and_unobserved_tail(self):
        self.fit['timer_segments'][1].update(start_s=14,end_s=21)
        report = self.check()
        self.assertEqual(report['fit']['after_stop_s'],1)
        self.assertEqual(report['fit']['unknown_s'],4)
        self.assertEqual(len(report['issues']),3)
        self.assertEqual(report['observer']['timer_s'],10)
        self.assertEqual(report['fit']['timer_s'],12)

    def test_disagree_with_power(self):
        self.assertTrue(any('map_s' in i for i in self.check(duration=9.01)['issues']))
        self.assertTrue(any('无字段' in i for i in self.check(mode='stock',duration=0)['issues']))
        self.assertFalse(self.check(mode='field',duration=7)['issues'])

    def test_same_ms_and_intervals(self):
        spans = [dict(start_ms=0,end_ms=10,view='shown'),
                 dict(start_ms=10,end_ms=10,view='unknown'),
                 dict(start_ms=10,end_ms=20,view='away')]
        result = visibility.count(spans,[(1,3),(6,10),(10,16)])
        self.assertEqual(result['min_fraction'],.5)
        self.assertEqual(result['unknown_s'],0)
        self.assertIsNone(visibility.count(spans,[(0,0)])['max_fraction'])
        self.assertEqual(visibility.count(spans,[(2,6),(15,28)])['after_stop_s'],.008)

    def test_invalid_or_pending_log(self):
        for changes in (dict(initial=None),dict(initial='fake'),dict(version=1),dict(version=True)):
            with self.assertRaises(ValueError):
                self.read(**changes)
        for index,kind in ((2,'shown'),(3,'away'),(7,'away')):
            events = list(self.log['events'])
            events[index] = dict(events[index],kind=kind)
            with self.assertRaises(ValueError):
                self.read(events=events)
        for changes in (dict(warnings=['clock']),dict(events=self.log['events'][:-1],state='stopped')):
            rows,observer = self.read(**changes)
            self.assertTrue(observer['issues'])
            self.assertIsNone(visibility.compare(observer,rows,self.fit))
        self.csv.write_text('kind,at_s\nstop,20\n')
        self.assertNotIn('map_spans',self.read()[1])

    def test_html(self):
        self.assertEqual(visibility_block({}),'')
        section = visibility_block(dict(observer=self.read()[1],map_visibility=self.check()))
        self.assertIn('至少 80%',section)
        self.assertEqual(section.count('<rect '),4)
        self.assertNotIn('field01',section)
        self.assertNotIn('script',section)

    def test_snapshots(self):
        from PIL import Image
        from tools.visibility_screens import classify,spans
        screen = Image.new('RGB',(260,260))
        self.assertEqual(classify(screen),'away')
        for i,color in enumerate(((0,255,255),(170,85,0),(0,255,0))):
            screen.paste(color,(0,i,100,i+1))
            self.assertEqual(classify(screen),'unknown' if i<2 else 'shown')
        frames = spans([100,1100,2100,3601,4501],['shown','shown','away','away','away'],5000)
        self.assertEqual([(s['view'],s['end_ms']) for s in frames],
                         [('unknown',100),('shown',1100),('unknown',3601),('away',4501),('unknown',5000)])

    def test_archived_estimates(self):
        root = Path('docs/measurements/visibility')
        data = json.loads((root/'screens.json').read_text())
        source = json.loads((root.parent/'pulse/report.json').read_text())['runs']
        for tag,run in data.items():
            self.assertEqual(run['sha256'],source[tag]['decoded']['sha256'])
            self.assertEqual(run['map_frames'],163 if tag=='pulse-map' else 0)
            actions = source[tag]['actions_ms']
            start = actions['start']
            windows = [(0,actions['pause']-start),(actions['resume']-start,actions['stop']-start)]
            self.assertEqual(visibility.count(run['intervals'],windows),run['estimated']['observer'])
        long = json.loads((root/'summary.json').read_text())
        self.assertEqual(long['source'],'synthetic')
        self.assertTrue(long['review'])
        self.assertEqual(long['map_visibility']['observer'],long['map_visibility']['fit'])
        self.assertEqual(long['map_visibility']['fit']['min_fraction'],.8)
