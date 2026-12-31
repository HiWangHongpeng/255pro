import json
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from xml.etree import ElementTree

from tools.fit_source import developer_summary
from tools.gap_report import developer_section
from tools.write_trial import calls,contributor


def snippet(mode):
    rows = ['MODE61,0,%d,0,%s'%(mode,'created' if mode else 'none')]
    count = 0
    for i,state in enumerate([0,3,2,3,1,0],1):
        rows.append(f'STATE59,{i},{i*1000},{state},{int(not state)},{int(state in (1,2))},-1,0,-1')
        if state==3:
            count += 1
            rows.append('MODE61,%d,%d,%d,%s'%(i,mode,count,'sent' if mode>1 else 'skip'))
    return '\n'.join(rows)


class WriteTrial(TestCase):
    def test_calls(self):
        for i,label in enumerate(('permission','register','session','record')):
            self.assertEqual(calls(snippet(i),label),dict(fixes=2,created=i>0,updates=2 if i>=2 else 0))
        text = snippet(3)
        for bad in ('',snippet(2),text.replace('sent','skip'),text.replace('created','none'),
                    text.replace('MODE61,2','MODE61,1'),text+'\nERROR: FIT UPDATE',
                    text.replace('MODE61,4,3,2,sent',''),text+'\nMODE61,6,3,3,sent'):
            with self.assertRaises(ValueError):
                calls(bad,'record')

    def test_unset_is_not_zero(self):
        desc = dict(field_definition_number=0,field_name='fr255_fixes',fit_base_type_id=134,
                    native_mesg_num=20,developer_data_index=7,key=4,units='count')
        def decode(raw,second,mode='register',field=desc):
            msg = SimpleNamespace(name='record',get_developer_field=lambda i,n:
                                  SimpleNamespace(size=4,get_value=lambda:second) if (i,n)==(7,0) else None)
            return contributor(dict(field_description_mesgs=[field],
                                     record_mesgs=[dict(developer_fields={4:raw})]),[msg],mode)
        self.assertEqual(decode(4294967295,None)['values'],[None])
        self.assertEqual(decode(0,0)['values'],[0])
        for raw,second,mode in [(0,None,'register'),(1,2,'record'),(0,0,'permission'),(0,0,'session')]:
            with self.assertRaises(ValueError):
                decode(raw,second,mode)
        with self.assertRaises(ValueError):
            decode(1,1,field=dict(desc,units='s'))
        self.assertIsNone(contributor(dict(record_mesgs=[{}],session_mesgs=[{}]),[],'permission'))

    def test_developer_metadata(self):
        sensitive = SimpleNamespace(name='private-sensor',value=0,has_value=lambda:True)
        rows = [SimpleNamespace(name='record',developer_fields=[sensitive]*2),
                SimpleNamespace(name='record',developer_count=0),
                SimpleNamespace(name='record',developer_count=1,developer_value=False),
                SimpleNamespace(name='lap',developer_fields=[sensitive]),
                SimpleNamespace(name='session',developer_fields=[]),
                SimpleNamespace(name='field_description')]
        data = developer_summary(rows)
        self.assertEqual(data,dict(record=2,record_with_value=1,lap=1,session=0,descriptions=1,max_per_record=2))
        self.assertNotIn('private',json.dumps(data))
        clean = dict(fit=dict(source={}))
        self.assertFalse(developer_section({'base':clean}))
        html = developer_section({'base':clean,'<field>':dict(fit=dict(source=dict(developer=data))),
                                  'unverified':dict(fit={})})
        self.assertIn('缺少来源检查',html)
        self.assertIn('&lt;field&gt;',html)
        self.assertIn('逐条记录 2 条，其中有值 1 条',html)
        self.assertIn('逐条记录 0 条',html)
        self.assertNotIn('private',html)

    def test_archived_modes(self):
        from tools.write_report import LABELS,render,timeline
        from tools.pulse_trial import state_changes
        from tools.edge_trial import profile_stats
        from tools.pulse_trial import running_times
        root = Path('docs/measurements/write')
        data = json.loads((root/'report.json').read_text())
        runs = data['runs']
        self.assertEqual(set(runs),set(LABELS))
        self.assertEqual(len({r['program'] for r in runs.values()}),4)
        self.assertEqual(len({r['decoded']['sha256'] for r in runs.values()}),4)
        previous = json.loads((root.parent/'counter/report.json').read_text())
        self.assertEqual({r['gpx'] for r in runs.values()},{previous['runs']['pulse-map']['gpx']})
        for tag,r in runs.items():
            text = (root/(tag+'.csv')).read_text()
            trace = state_changes(text)
            self.assertEqual(r['trace'],trace)
            self.assertEqual(calls(text,tag.split('-')[1]),r['calls'])
            stats = profile_stats(text,trace['valid'],trace['waiting'])
            stats['running'] = running_times(text)
            self.assertEqual(stats,r['performance'])
            self.assertEqual(stats['running']['fixes'],r['calls']['fixes'])
            self.assertEqual(len(r['position_s']),r['fit']['timer_gps'])
            self.assertTrue(r['decoded']['timing_agrees'] and r['fit']['crc'])
            self.assertFalse(r['operations']['extra'] or r['operations']['missing'])
        registered = runs['pulse-register']
        self.assertEqual(registered['layout']['record'],registered['decoded']['records'])
        self.assertEqual(registered['layout']['record_with_value'],0)
        self.assertEqual(set(registered['contribution']['values']),{None})
        session = runs['pulse-session']
        self.assertEqual(session['contribution']['values'],[session['calls']['fixes']])
        self.assertFalse(session['layout']['record'])
        per_record = runs['pulse-record']
        self.assertEqual(per_record['layout']['record_with_value'],per_record['decoded']['records'])
        self.assertEqual(per_record['fit']['max_gap_s'],1)
        self.assertFalse(any(runs['pulse-permission']['layout'].values()))
        svg = timeline(data)
        self.assertEqual(svg,(root/'timeline.svg').read_text())
        lines = ElementTree.fromstring(svg).findall('.//{*}path[@stroke-width="2.5"]')
        self.assertEqual(len(lines),sum(len(r['position_s']) for r in runs.values()))
        page = render(data)
        self.assertNotIn('<script',page)
        self.assertEqual(page.count('type="radio"'),3)
