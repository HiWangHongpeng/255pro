from pathlib import Path
from unittest import TestCase

from PIL import Image

from tools.pulse_trial import label,offset,running_times,screen_issues,state_changes,templates


def sample():
    rows = []
    for i in range(1,68):
        # 第 2 秒暂停，第 4 秒恢复并开始累计偏航。
        off = 19<=i<30 or 55<=i<66
        since = next((a for a,b in [(4,19),(20,30),(40,55),(56,66)] if a<=i<b),None)
        paused = i in (2,3)
        clear = i*1000 if i in (30,66) else -1
        if i in (19,55):
            rows.extend(f'HAPTIC59,{i},{key},1' for key in ('allowed','call','returned'))
        rows.append(f'STATE59,{i},{i*1000},{2 if paused else 3},0,{int(paused)},'
                    f'{since*1000 if since else -1},{int(off)},{clear}')
    return '\n'.join(rows)


class Pulse(TestCase):
    def test_independent_durations(self):
        out = state_changes(sample())
        self.assertEqual(out['issues'],[])
        self.assertEqual([r['confirmation_ms'] for r in out['changes']],[15000,10000]*2)
        self.assertEqual([r['vibration'] for r in out['changes']],['returned',None]*2)

    def test_respect_silent_mode(self):
        muted = sample().replace('HAPTIC59,19,allowed,1\nHAPTIC59,19,call,1\nHAPTIC59,19,returned,1',
                                 'HAPTIC59,19,allowed,0')
        out = state_changes(muted)
        self.assertFalse(out['issues'])
        self.assertEqual(out['changes'][0]['vibration'],'silent')

    def test_stop_is_separate_from_pause(self):
        text = sample()+'\nSTATE59,68,68000,1,0,1,-1,0,-1'
        out = state_changes(text)
        self.assertEqual((out['paused'],out['stopped']),(2,1))
        self.assertFalse(out['issues'])
        self.assertTrue(state_changes(text.replace('68000,1,0,1','68000,2,0,1'))['issues'])
        self.assertTrue(state_changes(text.replace('68000,1,0,1,-1','68000,1,0,1,67000'))['issues'])

    def test_after_save(self):
        text = sample()+'\nSTATE59,68,68000,0,1,0,-1,0,-1'
        out = state_changes(text)
        self.assertEqual(out['waiting'],[68])
        self.assertFalse(out['issues'])
        for bad in ('3,1,0,-1,0,-1','0,0,0,-1,0,-1','0,1,0,68000,0,-1','0,1,0,-1,0,57000'):
            self.assertTrue(state_changes(text.replace('68000,0,1,0,-1,0,-1','68000,'+bad))['issues'])

    def test_broken_evidence(self):
        data = sample()
        for bad in (data.replace('HAPTIC59,19,returned,1',''),
                    data+'\nHAPTIC59,21,call,1',
                    data.replace('STATE59,19,19000','STATE59,19,18999'),
                    data.replace('STATE59,2,2000,2,0,1,-1','STATE59,2,2000,2,0,1,1000'),
                    data.replace('HAPTIC59,19,call,1','HAPTIC59,19,call,1\nHAPTIC59,19,call,1')):
            self.assertTrue(state_changes(bad)['issues'])
        for bad in ('',data.replace('STATE59,20,','STATE59,19,'),data+'\nERROR: MAP OFF'):
            with self.assertRaises(ValueError):
                state_changes(bad)

    def test_preview_requires_empty_navigation(self):
        from tools.edge_trial import profile_stats
        log = ('FIX19,9000,2,1,1\nNAV25,1,null,0,-1,1,0\n'
               'FR08,9010,1,10,3,6,0,21,122560,122728,135768,258496,0,1')
        self.assertEqual(profile_stats(log,1,[1])['fixes'],1)
        with self.assertRaises(ValueError):
            profile_stats(log,1)
        for bad in (log.replace('null','5'),log+'\nHOLD35,1,PAUSED',
                    log+'\nRET31,1,OFF,-,-',log.replace('0,-1,1','0,20,1')):
            with self.assertRaises(ValueError):
                profile_stats(bad,1,[1])

    def test_diagnostics_align(self):
        text = sample()
        for line in text.splitlines():
            if line.startswith('STATE59,'):
                _,seq,t,_,_,paused,_,off,_ = line.split(',')
                text += f'\nFIX19,{t},2,1,1\nNAV25,{seq},15,6,0,1,{off}'
                if paused=='1':
                    text += f'\nHOLD35,{seq},PAUSED'
        self.assertFalse(state_changes(text)['issues'])
        for bad in (text.replace('FIX19,1000,','FIX19,1001,'),text.replace('HOLD35,2,','HOLD35,1,'),
                    text.replace('NAV25,19,15,6,0,1,1','NAV25,19,15,6,0,1,0')):
            with self.assertRaises(ValueError):
                state_changes(bad)

    def test_running_times(self):
        rows = []
        for i in range(1,23):
            flags = {1:'2,0,1',22:'0,1,0'}.get(i,'3,0,0')
            elapsed = 900 if i in (1,22) else i
            rows += [f'STATE59,{i},{i*1000},{flags},-1,0,-1',f'FR08,{i*1000+elapsed},{i},{elapsed},0']
        self.assertEqual(running_times('\n'.join(rows)),dict(fixes=20,p95_ms=20,max_ms=21))
        with self.assertRaises(ValueError):
            running_times('\n'.join(rows[:-3]))

    def test_trajectory(self):
        self.assertEqual([offset(s) for s in (16,17,24,26,35,50,71,79)],[48,51,72,72,72,72,24,0])
        self.assertEqual([offset(s) for s in (104,105,120,142,150,162)],[48,51,72,24,0,0])

    def test_header_templates(self):
        masks = templates()
        for file,expected in [('rejoin/95','off'),('rejoin/100','back'),
                              ('pulse/ready','other'),('ram/calibration','pause'),('arrival/end-map-112','other')]:
            with Image.open(Path('docs/measurements')/(file+'.png')) as source:
                shot = source.convert('RGB')
                if shot.width>260:
                    shot = shot.crop((80,184,340,444))
                self.assertEqual(label(shot,*masks),expected)

    def test_recorded_pulse(self):
        import json
        from tools.edge_trial import profile_stats
        root = Path('docs/measurements/pulse')
        report = json.loads((root/'report.json').read_text())
        spec = json.loads((root/'package.json').read_text())
        run = report['runs']['pulse-map']
        self.assertEqual(run['program'],spec['programs']['field.prg']['sha256'])
        text = (root/'probe.csv').read_text()
        trace = state_changes(text)
        self.assertEqual(trace,report['trace'])
        self.assertEqual([r['vibration'] for r in trace['changes']],['returned',None]*2)
        self.assertTrue(trace['waiting'] and trace['paused'])
        perf = profile_stats(text,trace['valid'],trace['waiting'])
        perf['running'] = running_times(text)
        self.assertEqual(perf,report['performance'])
        self.assertEqual(perf['running']['fixes']+len(trace['waiting'])+trace['paused']+trace['stopped'],trace['valid'])
        masks = templates()
        for t,expected in [(30,'pause'),(45,'other'),(56,'off'),(85,'back'),(125,'off'),(156,'back')]:
            with Image.open(root/f'pulse-map-{t}.png') as image:
                self.assertEqual(label(image.convert('RGB'),*masks),expected)
        for row in report['runs'].values():
            self.assertTrue(row['decoded']['timing_agrees'])
            self.assertEqual(row['decoded']['pauses'],1)
            self.assertEqual(row['decoded']['laps'],2)
            self.assertFalse(row['operations']['missing'] or row['operations']['extra'])

    def test_screen_windows(self):
        def spans(*times):
            return [dict(entry_ms=[x*1000-800,x*1000+200]) for x in times]
        good = dict(pause=spans(27),off=spans(51,121),back=spans(82,153),missing_red=[0,1])
        self.assertFalse(screen_issues('sample',good))
        for bad in [dict(off=spans(33,120)),dict(back=spans(82)),dict(missing_red=[50])]:
            self.assertTrue(screen_issues('sample',{**good,**bad}))
