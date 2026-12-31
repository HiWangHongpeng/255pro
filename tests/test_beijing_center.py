import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from tools.beijing import Grid
from tools.beijing_build import build
from tools.beijing_center import Center
from tools.beijing_hd import OFFSET
from tools.beijing_resources import module
from tools.beijing_trial import SITES,simulated_pixel
from tools.center_detail import measure
from tools.center_review import levels,latency


class CenterGrid(TestCase):
    def test_grid_size(self):
        g,base = Center(),Grid(4)
        self.assertEqual(g.point(116.3975,39.916),(4224,3456))
        self.assertEqual((g.sx,g.sy),(2*base.sx,2*base.sy))
        self.assertEqual(g.cols*g.rows,99)
        self.assertTrue(g.includes(*SITES[0][1:]))
        self.assertFalse(g.includes(*SITES[16][1:]))
        self.assertGreater(OFFSET,base.cols*base.rows)
        code = module(base,base.cols,base.rows,base.side,[1,OFFSET],detail=g)
        for token in [f'LEFT={g.west}d',f'TOP={g.north}d','WIDTH=8448','HEIGHT=6912','SIZE=768']:
            self.assertIn(token,code)

    def test_hysteresis_all_sides(self):
        g = Center()
        for fn in [lambda d:(d,2600),lambda d:(8447-d,2600),
                   lambda d:(1500,d),lambda d:(1500,6911-d)]:
            route = []
            for dist in [121,154,155,153,131,130,132,155]:
                x,y = fn(dist)
                p = (g.west+x/g.sx,g.north-y/g.sy)
                self.assertEqual(simulated_pixel(g,*p),(x,y))
                route.append(p)
            self.assertEqual(levels(route,True),[4,4,2,2,2,4,4,2])
            self.assertEqual(levels(route,False),[4]*8)

    def test_no_pairs_across_outside_points(self):
        g = Center()
        x,y = 116.3975,39.916
        pt = (x,y)
        nxt = (x+.25/g.sx,y)
        counts = measure([(4,[pt,pt,nxt,(117.3,39.9),pt]),(6,[pt,nxt]),(1,[pt,nxt])])
        for v in counts.values():
            self.assertEqual(v['pairs'],1)
            self.assertEqual(v['inner'],1)

    def test_reuse_labels(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            with patch.dict('tools.beijing_build.OUTPUTS',{'labels':path,'center':path/'next'}), \
                    patch('tools.beijing_center.generate') as draw:
                build('center')
                self.assertEqual(draw.call_args.args[-2:],(path,path/'next'))

    def test_missing_counted_in_p95(self):
        candidates = [[n] for n in range(4,24)]
        first = {n:n*1000+500 for n in range(4,23)}
        self.assertEqual(latency(first,candidates)['p95_ms'],500)
        first.pop(21)
        self.assertIsNone(latency(first,candidates)['p95_ms'])

    def test_resources(self):
        root = Path('docs/measurements/beijing/center')
        info = json.loads((root/'report.json').read_text())
        report = json.loads((root/'detail.json').read_text())
        self.assertEqual(info['detail'],Center().description())
        self.assertEqual(info['tiles'],2046)
        self.assertEqual(info['tiles'],report['unchanged_tiles']+info['detail']['tiles'])
        self.assertEqual(info['outer_sha256'],report['outer_sha256'])
        self.assertEqual(info['resource_sha256'],report['resource_sha256'])
        self.assertEqual(report['labels_inside'],[])
        self.assertGreater(report['minimum_road_pixels'],0)
        self.assertEqual(sum(report['inner_pixels'].values()),99*768**2)
        for row in report['counts'].values():
            self.assertLess(row['inner'],row['outer'])
            self.assertEqual(row['outer']-row['inner'],row['recovered']-row['lost'])


class FitSwitch(TestCase):
    def test_adjacent_unique_only(self):
        from tools.center_review import bracket
        times = [[0,45],[50,100]]
        fixes = [[40,[39]],[42,[41]],[44,[43]],[53,[52]]]
        self.assertEqual(bracket(fixes,times,41)['gap_s'],2)
        self.assertEqual(bracket(fixes,times,42)['inputs'],[41,43])
        self.assertIsNone(bracket(fixes,times,46))
        fixes[1][1].append(40)
        self.assertIsNone(bracket(fixes,times,42))
        self.assertIsNone(bracket(fixes*2,times,41))


class CenterEvidence(TestCase):
    root = Path('docs/measurements/beijing/center')

    def test_sites(self):
        report = json.loads((self.root/'sites/trial.json').read_text())
        self.assertEqual(len(report['sites']),18)
        for item in report['sites']:
            self.assertTrue(item['red'])
            self.assertGreaterEqual(item['match'],.90)
        self.assertEqual(report['memory']['unknown'],0)
        self.assertTrue(report['fit']['crc'])

    def test_controls_and_crossings(self):
        from tools.center_review import SLOTS
        from tools.center_trial import SECONDS
        test = self.root/'test'
        report = json.loads((test/'report.json').read_text())
        self.assertEqual(report['programs']['map']['iq'],json.loads((self.root/'sites/trial.json').read_text())['iq'])
        for slot in SLOTS:
            row = report[slot]
            self.assertTrue(row['crc'])
            self.assertEqual(len(row['lap_inputs']),2)
            self.assertEqual(len(row['timers']),2)
            self.assertEqual(row['memory']['samples'],4*SECONDS)
            self.assertEqual(row['memory']['unknown'],0)
            if slot=='control':
                continue
            frames = json.loads((test/f'{slot}-frames.json').read_text())
            stats = row['display']
            self.assertEqual(len(frames),stats['frames'])
            self.assertEqual(stats['missing_red'],sum(not r[5] for r in frames))
            self.assertEqual(stats['identified'],sum(r[2] is not None for r in frames))
            self.assertEqual(stats['identified'],sum(stats['levels'].values()))
            self.assertEqual([c['mpp'] for c in stats['changes']],[2,4,2] if slot=='map' else [4])
            self.assertEqual(stats['missing_red'],0)
            self.assertEqual(stats['identified'],len(frames))
            self.assertEqual(stats['delay']['hits'],stats['delay']['eligible'])
            self.assertEqual(stats['backwards'],0)
            self.assertEqual(stats['levels'],{k:sum(v.values()) for k,v in stats['legend'].items()})
        # 手工核对东城和香山比例尺，所有位置的文字图案都应与其中一种一致。
        from hashlib import sha256
        from PIL import Image
        for scale,n in [('2','00'),('4','16')]:
            with Image.open(self.root/f'sites/bj-{n}.png') as im:
                key = sha256(im.crop((109,204,151,220)).tobytes()).hexdigest()
            self.assertEqual(list(report['map']['display']['legend'][scale]),[key])
        self.assertEqual([item['input'] for item in report['crossings']],[45,160])
        for item in report['crossings']:
            self.assertIsNotNone(item['first_visible'])
            for name,span in item['fit'].items():
                self.assertIsNotNone(span,name)
                self.assertLess(span['inputs'][0],item['input'])
                self.assertGreaterEqual(span['inputs'][1],item['input'])
