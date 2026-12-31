import json
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase

from tools.activity_fit import end_trace,end_issues,lap_positions,marker_issues
from tools.lap_report import trace_detail


def lap(i,x):
    return SimpleNamespace(end_position_lat=x,end_position_long=0,timestamp=i*10000,total_distance=99)


def fix(t,x):
    return SimpleNamespace(timestamp=t*1000,position_lat=x,position_long=0)


class EndTrace(TestCase):
    def trace(self,coords,**kwargs):
        laps = [lap(i,x) for i,x in enumerate(coords,1)]
        checks = dict(count_ok=True,ordered=True,distance_m_ok=True)
        checks.update(kwargs)
        records = [fix(10,1),fix(11,0),fix(20,.3),fix(21,None),fix(22,.001),fix(27,.0001)]
        return end_trace(lap_positions(laps,lap(3,0)),checks,laps,records,[(0,12000),(18000,30000)])

    def test_after_last_match(self):
        row = self.trace([0,0,.0002])
        self.assertEqual(row,dict(last_match=2,remaining_laps=1,elapsed_s=10,timer_s=10,
                                  positions=2,max_departure_m=111.19,lap_distance_m=99))
        row = self.trace([0,.1,.0002])
        self.assertEqual((row['timer_s'],row['elapsed_s'],row['positions']),(14,20,4))
        self.assertEqual(row['lap_distance_m'],198)
        self.assertIn('此后计时内有 4 条位置',trace_detail(dict(end_trace=row)))

    def test_repeat_and_missing(self):
        for seq in ([0,.1,0],[0,0,0],[None,0,.1],[0,.1,None],[.1,.2,.3],[0],[]):
            self.assertIsNone(self.trace(seq))
        for key in ('ordered','count_ok'):
            row = self.trace([0,.1,.2],**{key:False})
            self.assertIsNone(row['positions'])
            self.assertIn('不足以核对',trace_detail(dict(end_trace=row)))
        self.assertIsNone(self.trace([0,.1,.2],distance_m_ok=False)['lap_distance_m'])
        self.assertIsNone(self.trace([.000000001,.1,.2]))

    def test_no_more_fixes(self):
        laps = [lap(1,0),lap(2,.1)]
        row = end_trace(lap_positions(laps,lap(1,0)),dict(ordered=True,count_ok=True,distance_m_ok=True),
                        laps,[fix(10,.001)],[(0,20000)])
        self.assertEqual(row['positions'],0)
        self.assertIsNone(row['max_departure_m'])
        self.assertTrue(end_issues(dict(end_trace=row)))
        self.assertFalse(end_issues({}))

    def test_archived_endpoint_trial(self):
        data = json.loads(Path('docs/measurements/endpoint/report.json').read_text())
        runs = data['runs']
        self.assertLessEqual(data['skew_ms'],250)
        self.assertEqual(len({r['gpx'] for r in runs.values()}),1)
        self.assertEqual(len({r['decoded']['sha256'] for r in runs.values()}),4)
        for tag,row in runs.items():
            near = tag.startswith('near')
            self.assertTrue(row['decoded']['timing_agrees'] and row['fit']['crc'])
            self.assertEqual(row['decoded']['pauses'],0)
            self.assertEqual(row['decoded']['laps'],2)
            self.assertFalse(row['operations']['extra'] or row['operations']['missing'])
            self.assertAlmostEqual(row['actions_ms']['lap'],13000 if near else 46000,delta=500)
            fit = row['fit']
            self.assertEqual(fit['lap_positions']['matching_laps'],[1])
            self.assertEqual(fit['finish']['record_to_lap_m'],0)
            self.assertEqual(fit['finish']['lap_to_session_m'],23.87 if near else 96.99)
            self.assertEqual(bool(marker_issues(fit)),not near)
            self.assertTrue(end_issues(fit))
            self.assertEqual(fit['end_trace']['timer_s'],75 if near else 42)
            self.assertGreater(fit['end_trace']['positions'],0)
            self.assertEqual(data['memory'][tag]['unknown'],0)
            self.assertEqual(data['memory'][tag]['samples'],352)

    def test_synthetic_control(self):
        data = json.loads(Path('docs/measurements/endpoint/long.json').read_text())
        for mode,index in [('first',1),('last',50)]:
            row = data[mode]
            self.assertEqual(row['lap_positions']['matching_laps'],[index])
            self.assertEqual(row['activity']['timer_gps'],36001)
            self.assertEqual(row['matched_actions'],52)
            self.assertFalse(marker_issues(row))
            self.assertEqual(row['review'],row['source_check']['issues']+end_issues(row))
        self.assertIsNone(data['last']['end_trace'])
        self.assertEqual(data['first']['end_trace']['positions'],35280)
        self.assertEqual(data['first']['end_trace']['lap_distance_m'],49000)


class EndTraceCommands(TestCase):
    def test_independent_threshold(self):
        from tempfile import TemporaryDirectory
        import subprocess
        import sys
        from importlib.util import find_spec
        if not (find_spec('garmin_fit_sdk') and find_spec('fit_tool')):
            self.skipTest('需要 FIT 依赖')
        from garmin_fit_sdk import Encoder,Profile

        enc = Encoder()
        def send(kind,**values):
            enc.on_mesg(Profile['mesg_num'][kind],values)
        t = 1104624000
        send('FILE_ID',manufacturer='development',product=0,type='activity',time_created=t)
        send('EVENT',timestamp=t,event=0,event_type=0)
        for i in range(21):
            # 往返 40 米，首圈终点离末圈终点约 20 米。
            x = (10-abs(10-i))*215
            send('RECORD',timestamp=t+i,position_lat=0,position_long=x,distance=2*i)
            if i in (10,20):
                send('LAP',timestamp=t+i,start_time=t+i-10,message_index=i//10-1,
                     total_timer_time=10,total_elapsed_time=10,total_distance=20,
                     lap_trigger=0 if i==10 else 7,end_position_lat=0,end_position_long=x)
        send('EVENT',timestamp=t+20,event=0,event_type=4)
        send('SESSION',num_laps=2,start_time=t,timestamp=t+20,total_timer_time=20,
             total_elapsed_time=20,total_distance=40,end_position_lat=0,end_position_long=2150)
        send('ACTIVITY',timestamp=t+20,num_sessions=1,total_timer_time=20)
        with TemporaryDirectory() as folder:
            path = Path(folder)/'private.fit'
            raw = bytes(enc.close())
            path.write_bytes(raw)
            marker = path.with_suffix('.gpx')
            marker.write_text('<gpx><trk><trkseg><trkpt lat="0" lon="0"/>'
                              '<trkpt lat="0" lon="0"/></trkseg></trk></gpx>')
            cmd = [sys.executable,'-m','tools.activity_fit',str(path),'--markers',str(marker)]
            normal = subprocess.run(cmd,capture_output=True,text=True)
            strict = subprocess.run([*cmd,'--check-summary'],capture_output=True,text=True)
            self.assertEqual(normal.returncode,0,normal.stderr)
            self.assertEqual(strict.returncode,1,strict.stderr)
            self.assertIn('较早分圈',strict.stderr)
            self.assertEqual(normal.stdout,strict.stdout)
            self.assertEqual(json.loads(strict.stdout)['end_trace']['positions'],10)
            self.assertEqual(path.read_bytes(),raw)
