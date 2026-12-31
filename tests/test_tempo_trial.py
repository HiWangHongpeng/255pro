import json
from pathlib import Path
import unittest
from xml.etree import ElementTree as ET
from tempfile import TemporaryDirectory

from tools.tempo_trial import (BREAK,MARKER,TAGS,LEAD,TAIL,order,selection,
                               trajectory,sequence,split,phase)


class Tempo(unittest.TestCase):
    def test_cross_over(self):
        _,targets,ids = selection()
        self.assertEqual((len(targets),len(ids)),(18,52))
        self.assertNotIn(MARKER,ids)
        self.assertTrue(all(i+d in ids for i in targets for d in (-1,0,1)))
        left,right = [order(ids,speeds) for speeds in TAGS.values()]
        self.assertEqual(len(left),222)
        self.assertEqual(sorted(left),sorted(right))
        self.assertEqual((left.index(MARKER),right.index(MARKER)),(55,159))
        self.assertEqual(left[LEAD:55],right[159+BREAK:-TAIL])
        self.assertEqual(left[55+BREAK:-TAIL],right[LEAD:159])
        self.assertEqual(left[55+BREAK:-TAIL:3],ids)

    def test_input(self):
        with TemporaryDirectory() as temp:
            path = Path(temp)/'cross.gpx'
            path.write_text('<gpx><trk><trkseg>'+''.join(
                f'<trkpt lat="{i}" lon="10"><ele>10</ele></trkpt>'
                for i in range(LEAD+4+TAIL))+'</trkseg></trk></gpx>')
            pts = ET.fromstring(trajectory(path,[3,0,0,1])).findall('.//{*}trkpt')
            self.assertEqual([int(p.get('lat')) for p in pts],[LEAD+3,LEAD,LEAD,LEAD+1])
            self.assertEqual(pts[-1].findtext('{*}time'),'2025-01-01T00:00:03Z')

    def series(self, seq):
        return [dict(frame=i,index=x,ms=i*1000,score=.9) for i,x in enumerate(seq)]

    def test_separator(self):
        a = self.series([1,2,MARKER,None,MARKER,1,2])
        passes,cut = split(a,2000)
        self.assertEqual(cut,[2000,4000])
        self.assertEqual([sequence(p) for p in passes],[[1,2],[1,2]])
        for seq,t in [([1,2],0),([1,MARKER,1,MARKER],1000),([MARKER],5000)]:
            with self.assertRaises(ValueError):
                split(self.series(seq),t)

    def test_skipped_frames(self):
        frames = self.series([1,1,2,2,None,3])
        data = phase(frames,self.series([1,3]),[2],[1,2,3])
        self.assertEqual(data['target_screen'],1)
        self.assertEqual(data['target_fit'],0)
        self.assertEqual(data['target_steps'],1)
        self.assertFalse(data['points'][1]['both_steps'])
        self.assertEqual(data['points'][1]['last_ms'],3000)
        self.assertEqual(data['points'][1]['first_ms'],2000)
        data = phase(self.series([1,3]),frames,[2],[1,2,3])
        self.assertEqual(data['missing_screen'],[2])
        self.assertEqual(data['points'][1]['saved_ms'],[2000,3000])
        self.assertEqual(data['target_steps'],0)
        self.assertIsNone(data['points'][1]['frame'])

    def test_unexpected(self):
        f = self.series([1,3,2])
        with self.assertRaises(ValueError):
            phase(f,f,[2],[1,2])
        self.assertTrue(phase(f,f,[2],[1,2,3])['screen_backwards'])

    def test_recorded(self):
        from PIL import Image
        import numpy as np
        from tools.crossing_trial import X,Y,KEEP,layers
        root = Path('docs/measurements/tempo')
        report = json.loads((root/'report.json').read_text())
        program,targets,ids = selection()
        self.assertEqual((report['program'],report['targets'],report['indices']),(program,targets,ids))
        self.assertLessEqual(report['skew_ms'],250)
        self.assertEqual(len({r['activity']['decoded']['sha256'] for r in report['runs'].values()}),2)
        for tag,speeds in TAGS.items():
            memory = report['memory'][tag]
            self.assertEqual((memory['samples'],memory['unknown']),(888,0))
            run = report['runs'][tag]
            self.assertEqual(run['frames'],888)
            expected = order(ids,speeds).index(MARKER)*1000
            for key in ('marker_screen_ms','marker_fit_ms'):
                first,last = run[key]
                self.assertLessEqual(expected-3000,first)
                self.assertLessEqual(first,last)
                self.assertLessEqual(last,expected+BREAK*1000+3000)
            activity = run['activity']
            self.assertTrue(activity['crc'] and activity['decoded']['timing_agrees'])
            for speed,group in run['passes'].items():
                self.assertEqual([p['index'] for p in group['points']],ids)
                goals = [p for p in group['points'] if p['index'] in targets]
                self.assertEqual(sum(p['frames']>0 for p in goals),group['target_screen'])
                self.assertEqual(sum(bool(p['saved_ms']) for p in goals),group['target_fit'])
                self.assertEqual(sum(p['both_steps'] for p in goals),group['target_both_steps'])
                self.assertLessEqual(2*group['target_both_steps'],group['target_steps'])
                for p in goals:
                    i = p['index']
                    self.assertEqual(p['frame'] is None,p['frames']==0)
                    if not p['frames']:
                        self.assertIsNone(p['score'])
                        continue
                    self.assertGreaterEqual(p['score'],.8)
                    self.assertLessEqual(p['first_ms'],p['last_ms'])
                    if i not in (targets[0],targets[-1]) and p['both_steps']:
                        continue
                    image = np.asarray(Image.open(root/f'{tag}-{speed}-{i}.png'))
                    self.assertEqual(image.shape,(260,260,3))
                    self.assertTrue(np.all(image[128:133,128:133]==[255,0,0]))
                    self.assertTrue(np.any((layers(image[130+Y,130+X])==1)&KEEP))
                self.assertEqual((group['screen'],group['fit']),(52,52))
                self.assertEqual((group['target_screen'],group['target_fit'],group['target_steps']),
                                 (18,18,36))
                self.assertFalse(group['screen_backwards'] or group['fit_backwards'])
            self.assertEqual(run['unmatched_fixes'],0)
            self.assertEqual((activity['positions'],activity['decoded']['laps']),(159,26))
            self.assertEqual(memory['max_displayed_kB'],121.3)
            missing = [p for p in run['unidentified'] if p['ms']>=3000]
            if tag=='fast-map':
                self.assertEqual(missing,[dict(frame=887,ms=221875,red=False,background=164)])
                with Image.open(root/'fast-map-unconfirmed-887.png') as shot:
                    self.assertNotEqual(shot.getpixel((130,130)),(255,0,0))
            else:
                self.assertFalse(missing)
