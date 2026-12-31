import json
from math import degrees
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase

from tools.activity_fit import position_steps
from tools.position_trial import samples,render

BASE = 1234567000


def fix(second, meters, distance=None):
    return SimpleNamespace(timestamp=BASE+1000*second,position_lat=0,
                           position_long=None if meters is None else degrees(meters/6371000),
                           distance=distance)


def lap(start,end,x,y):
    return SimpleNamespace(start_time=BASE+start*1000,timestamp=BASE+end*1000,
                           start_position_lat=0,start_position_long=x,
                           end_position_lat=0,end_position_long=y,lap_trigger=2)


def run(records,laps=(),windows=((0,100),)):
    return position_steps(records,[(BASE+a*1000,BASE+b*1000) for a,b in windows],laps)


class PositionSteps(TestCase):
    def test_limits_before_rounding(self):
        for sec in range(1,6):
            for delta in (-.001,.001):
                bound = 15+sec*6
                steps = run([fix(0,0,1),fix(sec,bound+delta,4)])
                self.assertEqual(steps['checked_pairs'],1)
                self.assertEqual(bool(steps['jumps']),delta>0)
                if delta>0:
                    self.assertEqual(steps['jumps'][0],dict(start_s=0,end_s=sec,
                        limit_m=bound,displacement_m=bound,recorded_delta_m=3))
        self.assertEqual(run([fix(0,0),fix(6,500)])['checked_pairs'],0)

    def test_pause_and_duplicate_time(self):
        rows = [fix(0,0),fix(1,50),fix(1,5),fix(2,100)]
        d = run(rows)
        self.assertEqual((d['checked_pairs'],d['duplicate_fix_seconds']),(0,1))
        self.assertFalse(d['jumps'])
        self.assertFalse(run([fix(2,0),fix(3,50)],windows=((0,2),(3,10)))['jumps'])

    def test_distance_optional(self):
        for rows in ([fix(0,0,3),fix(1,50,1)],
                     [fix(0,0,1),fix(1,None,4),fix(1,50,5)],
                     [fix(0,None,1),fix(0,0,2),fix(1,50,5)],
                     [fix(0,0,1),fix(1,None,8),fix(2,50,5)]):
            self.assertNotIn('recorded_delta_m',run(rows)['jumps'][0])
        d = run([fix(0,0,1),fix(1,None,3),fix(2,50,5)])
        self.assertEqual(d['jumps'][0]['recorded_delta_m'],4)

    def test_split_boundaries(self):
        for at,lon,status in [(1,.001,'time'),(2,.001,'jump'),(3,.001,'jump'),
                              (3,0,'within'),(4,.001,'time'),(2,None,'missing')]:
            row = run([], [lap(0,2,0,0),lap(at,7,lon,0)])['splits'][0]
            self.assertEqual((row['status'],row['lap'],row['trigger']),(status,1,2))
        laps = [lap(0,2,0,0),lap(3,7,.001,0)]
        self.assertEqual(run([],laps,((0,2),(3,7)))['splits'][0]['status'],'pause')
        laps[1].start_position_lat = 91
        with self.assertRaisesRegex(ValueError,'越界'):
            run([],laps)

    def test_archived_pairs(self):
        data = json.loads(Path('docs/measurements/positions/report.json').read_text())
        self.assertEqual(len(data),22)
        self.assertEqual(len({r['sha256'] for r in data.values()}),22)
        self.assertEqual(sum(r['position_steps']['checked_pairs'] for r in data.values()),705)
        for group,tag,label,key in samples():
            r = data[group+'/'+tag]
            self.assertEqual(r['sha256'],key)
            self.assertTrue(r['timing_agrees'] and r['crc'])
            self.assertEqual(r['lap_positions']['matching_laps'],[1])
            self.assertEqual(r['lap_positions']['status'],'last' if tag.startswith('continuous-') else 'earlier')
            steps = r['position_steps']
            self.assertEqual(len(steps['jumps']),int(group=='drift'))
            self.assertEqual(len(steps['splits']),r['lap_check']['observed']-1)
            for s in steps['splits']:
                self.assertEqual(s['status'],'jump' if group=='drift' else 'within')
            if group=='drift':
                self.assertEqual(steps['jumps'][0]['displacement_m'],29.47)
                self.assertEqual(steps['splits'][0]['displacement_m'],33.99)
        page = render(data)
        self.assertEqual(page.count('短时大位移 · 定位'),22)
        for token in ('<script','https:','position_lat','position_long',str(BASE)):
            self.assertNotIn(token,page)

    def test_ten_hour_injection(self):
        data = json.loads(Path('docs/measurements/positions/long.json').read_text())
        self.assertEqual(data['source'],'synthetic')
        self.assertTrue(data['source_check']['issues'])
        self.assertEqual(data['matched_actions'],52)
        self.assertEqual(data['activity']['max_gap_s'],1)
        self.assertEqual(data['activity']['timer_gps'],36001)
        steps = data['position_steps']
        self.assertEqual(steps['checked_pairs'],35999)
        self.assertEqual([s['start_s'] for s in steps['jumps']],[18010,18011])
        self.assertEqual([s['lap'] for s in steps['splits'] if s['status']=='jump'],[25])
        self.assertEqual(sum(s['status']=='within' for s in steps['splits']),48)
