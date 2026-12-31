import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from zipfile import ZipFile

import numpy as np

from tools import screen_trial as trial
from bundle import digest


def strip(text, clock=False):
    if clock:
        table, height, width, top = trial.CLOCK, 24, 168, 7
        starts = [4,12,24,32,44,52,72,80,92,100,112,120]
    else:
        table, height, width, top = trial.MEM, 21, 134, 6
        starts = [14,22,30,42,54,62,70,82]
    pixels = np.full((height,width,4),255,np.uint8)
    for x,d in zip(starts,text):
        glyph = np.frombuffer(bytes.fromhex(table[int(d)]),np.uint8)
        bits = np.unpackbits(glyph).reshape(-1,8)
        pixels[top:top+len(bits),x:x+8,2] = 255*(1-bits)
    return pixels.tobytes()


class ScreenTrial(TestCase):
    def test_marker_route_and_ambiguity(self):
        pixels = np.zeros((260,260,4),np.uint8)
        a = (trial.Y==15) & trial.KEEP
        b = (trial.X==28) & trial.KEEP
        masks = np.array([a,b])
        self.assertFalse(trial.identify(pixels,masks)['marker'])
        pixels[128:133,128:133,2] = 255
        self.assertIsNone(trial.identify(pixels,masks)['index'])
        pixels[130+trial.Y[a],130+trial.X[a],:3] = (255,255,0)
        self.assertEqual(trial.identify(pixels,masks)['index'],0)
        self.assertIsNone(trial.identify(pixels,np.array([a,a]))['index'])
        pixels[128:133,128:133,2] = 0
        lost = trial.identify(pixels,masks)
        self.assertIsNone(lost['index'])
        self.assertEqual(lost['background'],0)
        with self.assertRaises(ValueError):
            trial.validate_masks(masks)

    def test_profile_is_excluded_from_match(self):
        graph = (trial.X>=-82) & (trial.X<=82) & (trial.Y>=31)
        self.assertFalse(trial.KEEP[graph].any())
        self.assertTrue(trial.KEEP[(trial.X==0) & (trial.Y==30)].all())
        self.assertTrue(trial.KEEP[(trial.X==83) & (trial.Y==31)].all())

    def test_memory_rejects_bad_readings(self):
        self.assertEqual(trial.digits(strip('11692524')),116.9)
        for data in (strip('12552564'),strip('25252524'),bytes(21*134*4)):
            with self.assertRaises(ValueError):
                trial.digits(data)

    def test_clock_checks_duration_and_range(self):
        self.assertEqual(trial.digits(strip('000223000223',True),clock=True),143)
        for data in ('000060000223','000224000223','000120000224'):
            with self.assertRaises(ValueError):
                trial.digits(strip(data,True),clock=True)

    def test_overlapping_capture_rejected(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'sample.zip'
            sample = dict(begin=12,end=15,label='label/test')
            with ZipFile(path,'w') as archive:
                archive.writestr('samples.json',json.dumps([sample,sample]))
                archive.writestr('label/test',strip('000220000223',True))
            with self.assertRaisesRegex(ValueError,'重叠'):
                trial.read_samples(path)

    def test_partial_label_excluded_and_lead_preserved(self):
        labels = [dict(label=i,begin=v,end=v+1) for i,v in enumerate((20,120,210))]
        frames = [dict(index=i,begin=v,end=v+1,marker=True,memory=112.2,score=1,margin=.6)
                  for i,v in enumerate((40,116,225))]
        result = trial.screen_stats(frames,labels,trial.SCHEDULE)
        self.assertEqual(result['before_label'],1)
        self.assertEqual(result['screen_minus_label'],dict(count=2,min_ms=-4,p95_ms=15,max_ms=15))
        self.assertEqual(result['observations'][0],[0,41,None,None])
        with self.assertRaisesRegex(ValueError,'倒序'):
            trial.first_seen(frames[::-1],'index')

    def test_no_position_and_duplicate(self):
        a,b,c = (22,114),(22.01,114),(22.02,114)
        r = trial.match_positions([a,c,c],[a,b,c])
        self.assertEqual((r['missing_indices'],r['repeated']),([1],1))
        self.assertEqual(trial.match_positions([b],[a,b,b])['unknown'],1)
        self.assertEqual(trial.match_positions([c,a],[a,b,c])['reversed'],1)
        self.assertIsNone(trial.stats([]))

    def test_bad_command_order(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'map.json'
            path.write_text(json.dumps(dict(trial.SCHEDULE,save=162900)))
            with self.assertRaisesRegex(ValueError,'时间'):
                trial.load_commands(path)

    def test_measured_series_and_inputs(self):
        root = Path('docs/measurements')
        programs = json.loads((root/'screen/programs.json').read_text())
        previous = json.loads((root/'clock/programs.json').read_text())
        self.assertEqual(programs['ordinary'],previous['map.prg'])
        self.assertEqual(programs['repeat'],programs['ordinary'])
        self.assertEqual(programs['timer'],previous['control.prg'])
        result = json.loads((root/'screen/results.json').read_text())
        self.assertEqual(result['sha256']['programs.json'],digest(root/'screen/programs.json'))
        self.assertEqual(result['sha256']['stress.gpx'],trial.INPUT)
        self.assertEqual(result['profile']['fixes'],144)
        self.assertEqual(result['profile']['used_max_bytes'],122472)
        self.assertEqual(result['diagnostic_holds'],0)
        for name,peak,p95 in [('ordinary',116.9,501),('diagnostic',118.4,606)]:
            run = result['runs'][name]
            screen = run['screen']
            self.assertEqual(screen['memory_max_display'],peak)
            self.assertEqual(screen['missing_indices'],[143])
            self.assertEqual(screen['unidentified_samples'],0)
            self.assertEqual(screen['seen_in_pause'],11)
            self.assertEqual([v for _,v in screen['marker_changes']],[False,True,False,True,False])
            delta = [t-s for _,t,s,_ in screen['observations'] if t is not None and s is not None]
            self.assertEqual(trial.stats(delta),screen['screen_minus_label'])
            self.assertEqual(screen['screen_minus_label']['p95_ms'],p95)
            self.assertEqual([r['kind'] for r in run['fit']['operations']['missing']],['pause','resume'])
            self.assertTrue(any(name in issue for issue in result['issues']))
        self.assertEqual(result['runs']['ordinary']['fit']['positions']['missing_indices'],[38])
        self.assertEqual(result['runs']['repeat']['fit']['positions']['unique'],144)
        self.assertEqual(result['runs']['timer']['fit']['positions']['missing_indices'],[41])
        for run in result['runs'].values():
            fit = run['fit']
            self.assertTrue(fit['crc'] and fit['decoders_agree'])
            self.assertEqual(fit['finish']['first_lap_to_session_m'],0)
            self.assertEqual(fit['finish']['record_to_session_m'],1676.43)
            self.assertEqual(fit['timer_s'],fit['elapsed_s'])
            self.assertEqual([r['kind'] for r in fit['operations']['missing']],['pause','resume'])
            self.assertEqual([r['kind'] for r in fit['operations']['matched']],['manual','stop'])
