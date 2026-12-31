from pathlib import Path
from unittest import TestCase
import json

from tools.counter_trial import deltas,field_keys,paired_intervals,publications
from tools.replay_gaps import motion_ranges


class CounterTests(TestCase):
    def test_repeated_input(self):
        a,b,c = (0,0),(0,.0001),(0,.0002)
        route = [a,a,a,b,c,c,c,c]
        rows = [dict(elapsed_s=0,candidates=[0,1,2]),dict(elapsed_s=7,candidates=[4,5,6,7])]
        gap = dict(start_s=0,end_s=7,paused_s=0)
        result, = motion_ranges(route,rows,[gap])
        self.assertEqual(result,dict(pairs=12,repeated_s=[0,5],path_m=[22.24,22.24]))
        self.assertEqual(motion_ranges(route,rows,[dict(gap,paused_s=1)]),[None])
        for bad in (rows[:1],rows+rows[:1],rows[:1]+[dict(rows[1],candidates=[])]):
            self.assertEqual(motion_ranges(route,bad,[gap]),[None])

    def test_return_to_start_keeps_path(self):
        route = [(0,0),(0,.001),(0,0)]
        rows = [dict(elapsed_s=2,candidates=[0]),dict(elapsed_s=8,candidates=[2])]
        gap = dict(start_s=2,end_s=8,paused_s=0)
        self.assertEqual(motion_ranges(route,rows,[gap])[0]['path_m'],[222.39,222.39])
        self.assertEqual(motion_ranges(route,[dict(rows[0],candidates=[2]),
                                              dict(rows[1],candidates=[0])],[gap]),[None])

    def test_deltas_do_not_interpolate(self):
        gap = dict(start_s=2,end_s=24,paused_s=0)
        rows = [(2,4),(24,25)]
        self.assertEqual(deltas(rows,[gap]),[21])
        self.assertEqual(deltas(rows,[dict(gap,paused_s=4)]),[None])
        for bad in (rows[:1],rows[1:],rows+rows[1:],[(2,None),(24,25)]):
            self.assertEqual(deltas(bad,[gap]),[None])
        with self.assertRaises(ValueError):
            deltas([(2,8),(24,None),(25,7)],[gap])

    def test_pair_by_elapsed_time(self):
        def row(*times):
            return dict(fit=dict(position_gaps=[dict(start_s=a,end_s=b,input_motion=None)
                                                for a,b in times]))
        runs = {'pulse-map': row((35,57),(13,20)), 'pulse-control':row((35,57),(22,36)),
                'pulse-probe':dict(row(),windows=[[0,27],[35,163]])}
        positions = [(13,12),(22,21),(35,27),(36,28),(56,48),(57,49)]
        a,b,c = paired_intervals(runs,positions)
        self.assertIsNone(a['fix_delta'])
        self.assertIsNone(b['inside'])
        self.assertIsNone(b['fix_delta'])
        self.assertEqual(c['inside'],2)
        self.assertEqual(c['fix_delta'],22)
        self.assertEqual(set(c['sources']),{'pulse-map','pulse-control'})

    def test_replay_evidence(self):
        from tools.counter_report import render,standalone
        root = Path('docs/measurements/counter')
        data = json.loads((root/'report.json').read_text())
        previous = json.loads((root.parent/'pulse/report.json').read_text())
        for tag in ('pulse-map','pulse-control'):
            self.assertEqual(data['runs'][tag]['program'],previous['runs'][tag]['program'])
            self.assertEqual(data['runs'][tag]['gpx'],previous['runs'][tag]['gpx'])
        counts = data['counter']
        self.assertEqual(counts['logged'],len(publications((root/'probe.csv').read_text())))
        self.assertEqual(counts['session'],counts['logged'])
        self.assertEqual(data['intervals'],paired_intervals(data['runs'],counts['positions']))
        for tag,run in data['runs'].items():
            self.assertEqual(len(run['position_s']),run['fit']['timer_gps'])
            self.assertTrue(run['fit']['crc'] and run['decoded']['timing_agrees'])
        self.assertEqual(data['runs']['pulse-probe']['fit']['max_gap_s'],1)
        self.assertEqual(data['runs']['pulse-map']['fit']['max_gap_s'],22)
        window, = (r for r in data['intervals'] if r['start_s']==35 and r['end_s']==57)
        self.assertEqual((window['fix_delta'],window['inside']),(22,21))
        self.assertEqual(window['sources']['pulse-map']['repeated_s'],[17,23])
        self.assertEqual(standalone(data),(root/'timeline.svg').read_text())
        html = render(data)
        self.assertNotIn('<script',html)
        self.assertEqual(html.count('type="radio"'),len(data['intervals']))

    def test_isolated_experiment(self):
        from tools.counter_report import render,standalone
        from tools.pulse_trial import state_changes
        root = Path('docs/measurements/counter/fixed')
        base = json.loads((root.parent/'report.json').read_text())
        data = json.loads((root/'report.json').read_text())
        self.assertTrue(data['isolate'])
        self.assertEqual(data['runs']['pulse-probe']['program'],base['runs']['pulse-probe']['program'])
        self.assertEqual(data['intervals'],paired_intervals(data['runs'],data['counter']['positions']))
        self.assertEqual(standalone(data),(root/'timeline.svg').read_text())
        for tag,run in data['runs'].items():
            self.assertEqual(run['gpx'],base['runs'][tag]['gpx'])
            self.assertTrue(run['fit']['crc'] and run['decoded']['timing_agrees'])
            log = (root/('probe.csv' if tag=='pulse-probe' else tag+'.csv')).read_text()
            self.assertEqual(state_changes(log),run.get('trace',data['trace']))
            if tag=='pulse-map':
                self.assertNotIn('COUNT60,',log)
            else:
                counter = data['counter' if tag=='pulse-probe' else 'constant']
                self.assertEqual(counter['logged'],len(publications(log)))
                self.assertEqual(counter['session'],counter['logged'])
                self.assertEqual([t for t,_ in counter['positions']],run['position_s'])
        self.assertEqual({v for t,v in data['constant']['positions']},{0})
        self.assertIn('固定值',render(data))

    def test_two_indices(self):
        record = dict(developer_data_index=2,field_definition_number=0,field_name='fr255_fixes',
                      native_mesg_num=20,fit_base_type_id=134,units='count',key=5)
        total = dict(record,native_mesg_num=18,field_definition_number=1,field_name='fr255_total',key=4)
        def load(*descs):
            return field_keys(dict(field_description_mesgs=descs))
        self.assertEqual(load(total,record),{1:(2,4),0:(2,5)})
        for bad in (dict(total,developer_data_index=4),dict(total,fit_base_type_id=2),
                    dict(total,key=5),dict(total,native_mesg_num=20),dict(total,units='m'),dict(total,field_name='fr255_other')):
            with self.assertRaises(ValueError):
                load(record,bad)
        with self.assertRaises(ValueError):
            load(record,total,record)

    def test_only_during_timer(self):
        text = '''COUNT60,0,0
STATE59,1,1000,3,0,0,-1,0,-1
COUNT60,1,1
STATE59,2,2000,2,0,1,-1,0,-1
STATE59,3,3000,3,0,0,-1,0,-1
COUNT60,3,2
STATE59,4,4000,1,0,1,-1,0,-1
COUNT60,4,0
STATE59,5,5000,0,1,0,-1,0,-1'''
        self.assertEqual(publications(text),[1000,3000])
        for bad in ('',text+'\nERROR: FIT COUNTER OFF',text.replace('COUNT60,1,1',''),
                    text.replace('COUNT60,3,2','COUNT60,3,1'),text.replace('COUNT60,3,2',''),
                    text.replace('COUNT60,3,2','COUNT60,2,2'),
                    text.replace('COUNT60,1,1','COUNT60,1,1\nCOUNT60,1,0')):
            with self.assertRaises(ValueError):
                publications(bad)
