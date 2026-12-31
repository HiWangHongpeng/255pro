import json
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase

from tools.gap_compare import Track, anchors, compare_runs, compare_span
from tools.gap_report import render
from tools.gap_trial import verify


GAP = dict(start_s=60, end_s=68, timer_s=8, paused_s=0,
           records_inside=7, heart_inside=7, cadence_inside=7)


def record(t, x, y=0):
    return SimpleNamespace(timestamp=100000+t*1000, position_long=x/111195, position_lat=y/111195)


def track(records, windows=((0,140),), losses=()):
    result = Track(losses)
    result.capture(records, [(100000+1000*a,100000+1000*b) for a,b in windows])
    return result


def line(*, skip=(), speed=1, offset=0, **kwargs):
    return track([record(t,t*speed,offset) for t in range(141) if t not in skip],**kwargs)


def run(name, mode):
    return dict(run_id=name,mode=mode,fit=dict(position_gaps=[GAP]),review=[])


class MatchGaps(TestCase):
    def setUp(self):
        self.target = line(skip=range(61,68))
        self.anchors,err = anchors(self.target,GAP)
        self.assertIsNone(err)

    def test_different_speeds(self):
        fast = compare_span(line(speed=2,offset=3),self.anchors)
        slow = compare_span(line(speed=.8,offset=-2),self.anchors)
        self.assertEqual(fast['status'], 'continuous')
        self.assertEqual(slow['status'], 'continuous')
        self.assertLess(fast['end_s'],GAP['start_s'])
        self.assertGreater(slow['end_s'],GAP['end_s'])
        self.assertEqual(fast['max_gap_s'],1)
        self.assertEqual(compare_span(line(offset=12),self.anchors),dict(status='missing'))

    def test_all_controls_and_five_second_boundary(self):
        runs = [run('f','field'),run('a','stock'),run('unrelated','long')]
        tracks = dict(f=self.target, a=line(skip=range(61,65)))
        self.assertEqual(compare_runs(runs,tracks)['counts'],{'one_control':1})
        runs.append(run('b','stock'))
        for ref, expected in [(line(), 'check_first'), (line(skip=range(61,66)), 'nearby_gap'),
                              (line(offset=20),'unresolved'), (line(losses=[(40,41)]),'unresolved')]:
            tracks['b'] = ref
            result = compare_runs(runs,tracks)
            self.assertEqual(result['counts'],{expected:1})
            self.assertEqual(result['details'][0]['controls']['a']['max_gap_s'],5)
            self.assertEqual(result['field_runs'],['f'])
            self.assertNotIn('position_lat',json.dumps(result))
            self.assertNotIn('100000',json.dumps(result))

    def test_ambiguous_return_or_long_stop(self):
        out = [record(t,t) for t in range(141)]
        back = [record(t,280-t) for t in range(141,281)]
        repeated = track(out+back, windows=[(0,280)])
        self.assertEqual(compare_span(repeated,self.anchors)['status'],'ambiguous')
        self.assertEqual(anchors(repeated,GAP)[1],'ambiguous')
        reverse = track([record(t,140-t) for t in range(141)])
        self.assertEqual(compare_span(reverse,self.anchors)['status'],'order')
        stopped = track([record(t,40) for t in range(141)])
        self.assertEqual(compare_span(stopped,self.anchors)['status'],'ambiguous')

    def test_jump_in_bracket(self):
        baseline = line()
        baseline.mark_steps(dict(jumps=[dict(start_s=58,end_s=59)]))
        self.assertEqual(compare_span(baseline,self.anchors),dict(status='jump'))
        baseline.mark_steps(dict(splits=[dict(end_s=63,next_start_s=63,status='jump')]))
        self.assertEqual(compare_span(baseline,self.anchors),dict(status='jump'))
        baseline.mark_steps(dict(jumps=[dict(start_s=10,end_s=11)],splits=[dict(status='missing')]))
        self.assertEqual(compare_span(baseline,self.anchors)['status'],'continuous')
        self.target.jumps = [(59,60)]
        self.assertEqual(anchors(self.target,GAP)[1],'jump')

    def test_repeated_positions_in_bracket(self):
        baseline = line()
        baseline.repeats = [(50,58)]
        self.assertEqual(compare_span(baseline,self.anchors),dict(status='repeat'))
        baseline.repeats = [(2,10)]
        self.assertEqual(compare_span(baseline,self.anchors)['status'],'continuous')
        self.target.repeats = [(72,80)]
        self.assertEqual(anchors(self.target,GAP)[1],'repeat')

    def test_detour_or_reversed_core(self):
        detour = track([record(t,t,40 if 50<=t<=80 else 0) for t in range(141)])
        self.assertEqual(compare_span(detour,self.anchors)['status'],'missing_inside')
        reverse = track([record(t,128-t if 52<=t<=76 else t) for t in range(141)])
        self.assertEqual(compare_span(reverse,self.anchors)['status'],'order')

    def test_pause_loss_and_edges(self):
        for kwargs,reason in [(dict(windows=[(0,60),(68,140)]),'pause'),
                              (dict(losses=[(61,65)]),'loss'),
                              (dict(losses=[(44,45)]),'loss')]:
            other = line(skip=range(61,68),**kwargs)
            self.assertEqual(anchors(other,GAP)[1],reason)
            self.assertEqual(compare_span(other,self.anchors)['status'],reason)
        self.assertEqual(anchors(line(skip=range(60,68)),GAP)[1],'edge')
        self.assertEqual(anchors(line(),dict(start_s=1,end_s=12))[1],'short')
        self.assertEqual(anchors(line(speed=.4),GAP)[1],'near_static')
        dup = track([record(t,t) for t in sorted([*range(141),60])])
        self.assertEqual(anchors(dup,GAP)[1],'duplicate')
        self.assertEqual(compare_span(dup,self.anchors)['status'],'duplicate')

    def test_dateline(self):
        tr = track([])
        # 对换日线两侧的实测经度查询，不使用平面经度差。
        r = record(5,0)
        r.position_long=179.99999
        tr.capture([r],[(100000,110000)])
        self.assertEqual(tr.visit((0,-179.99999)),((0,0),None))

    def test_web_report(self):
        rows = [run('f','field'),run('a','stock')]
        rows[0]['review'] = ['<warning>']
        data = compare_runs(rows,dict(f=self.target,a=line()))
        page = render(dict(runs=rows,gap_comparison=data))
        self.assertNotIn('两端直线距离', page)
        rows[0]['fit']['position_gaps'] = [dict(GAP, displacement_m=2.02, recorded_delta_m=9.7)]
        page = render(dict(runs=rows,gap_comparison=data))
        self.assertIn('两端直线距离 2.0 米，FIT 累计里程增加 9.7 米', page)
        self.assertIn('只有一趟基线',page)
        self.assertIn('00:01:00',page)
        self.assertIn('&lt;warning&gt;',page)
        self.assertNotIn('<script',page)
        self.assertNotIn('http:',page)
        self.assertNotIn('https:',page)
        with self.assertRaises(ValueError):
            render(dict(runs=rows))

    def test_four_generated_fits(self):
        data = json.loads(Path('docs/measurements/gap-compare/synthetic.json').read_text())
        verify(data)
        self.assertEqual(len({r['sha256'] for r in data['runs']}),4)
        self.assertEqual(data['gap_comparison']['counts'],
                         dict(check_first=4,nearby_gap=4,unresolved=4))
        data['gap_comparison']['details'][0]['controls']['s2']['max_gap_s'] = 9
        with self.assertRaises(ValueError):
            verify(data)

    def test_full_batch_excludes_long_and_preserves_review(self):
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from tools.outdoor import audit
        from tools.power import COLUMNS

        def inspect_stub(path, *, markers, source_batch, losses, capture, reference):
            self.assertIsNone(reference)
            is_field = path.stem.startswith('f')
            if path.stem=='long':
                self.assertIsNone(capture)
            else:
                samples = [record(t,t) for t in range(141) if not is_field or t not in range(61,68)]
                capture(samples,[(100000,240000)])
            return dict(position_gaps=[GAP] if is_field else [])

        with TemporaryDirectory() as folder:
            root = Path(folder)
            rows = []
            for name,mode in (('s1','stock'), ('f1','field'), ('long','long'),
                              ('f2','field'), ('s2','stock')):
                (root/f'{name}.fit').write_text(name)
                rows.append(dict(zip(COLUMNS,map(str,[name,'fixture','fixture','x','test',mode,
                                      3600,0 if mode=='stock' else 3600,100,99,5,20,'fixture']))))
            with patch('tools.outdoor.inspect',side_effect=inspect_stub), \
                    patch('tools.outdoor.review',return_value=['保留']):
                result = audit(rows,root)
            self.assertEqual(result['gap_comparison']['counts'],{'check_first':2})
            self.assertTrue(all(row['review']==['保留'] for row in result['runs']))
            self.assertNotIn('position_long', json.dumps(result))

    def test_no_field_gaps(self):
        rows = [run('f','field'),run('a','stock')]
        rows[0]['fit']['position_gaps'] = []
        data = compare_runs(rows,dict(f=line(),a=line()))
        self.assertEqual(data['details'],[])
        self.assertIn('未检出',render(dict(runs=rows,gap_comparison=data)))
