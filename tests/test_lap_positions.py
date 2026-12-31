import json
from importlib.util import find_spec
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase, skipUnless

from tools.activity_fit import lap_positions, marker_issues
from tools.lap_report import render
from tools.lap_trial import schedule


def end(lat):
    return SimpleNamespace(end_position_lat=lat, end_position_long=0)


class LapPositions(TestCase):
    def test_every_lap(self):
        for selected in (1,2,3,4):
            result = lap_positions([end(i) for i in range(1,5)],end(selected))
            self.assertEqual(result['matching_laps'],[selected])
            self.assertEqual(result['status'],'last' if selected==4 else 'earlier')

    def test_multiple_or_absent(self):
        row = lap_positions([end(1),end(2),end(1)],end(1))
        self.assertEqual(row['status'],'repeated')
        self.assertEqual(row['matching_laps'],[1,3])
        for laps,session in [([],end(1)),([end(1)],end(None))]:
            self.assertEqual(lap_positions(laps,session)['status'],'unavailable')
        row = lap_positions([end(1),end(None)],end(1))
        self.assertEqual(row['missing_laps'],[2])
        self.assertEqual(row['status'],'incomplete')
        self.assertEqual(row['session_distances_m'],[0,None])
        with self.assertRaisesRegex(ValueError,'越界'):
            lap_positions([end(1),end(91),end(2)],end(1))

    def test_rounding_does_not_classify(self):
        row = lap_positions([end(89.999999)],SimpleNamespace(
            end_position_lat=89.999999,end_position_long=180/(2**31)))
        self.assertEqual(row['session_distances_m'],[0])
        self.assertEqual(row['status'],'different')
        data = dict(ends_ok=True,finish=dict(session_to_marker_m=30))
        self.assertEqual(marker_issues(data),[])
        data['marker_exceeded'] = dict(session_to_marker_m=True)
        self.assertTrue(marker_issues(data))

    def test_report(self):
        fit = dict(lap_positions=lap_positions([end(1),end(2)],end(1)),
                   finish=dict(record_to_lap_m=0,record_to_session_m=125,
                               lap_to_session_m=125),
                   lap_check=dict(count_ok=True,ordered=True))
        page = render([('<private>',fit)])
        self.assertIn('&lt;private&gt;',page)
        self.assertIn('第 1 圈',page)
        self.assertIn('只与较早一圈重合',page)
        for token in ('<script','https:', 'position_lat', 'position_long'):
            self.assertNotIn(token,page)

    def test_swap_schedule(self):
        log = dict(start=0,play=250,lap1=8000,lap2=30000,lap3=42000,stop=55000,save=55350)
        for name in ('a-map','b-control'):
            self.assertEqual(schedule(name,log)[0]['at_s'],8)
        for name in ('b-map','a-control'):
            with self.assertRaises(ValueError):
                schedule(name,log)
            self.assertEqual(schedule(name,dict(log,lap1=18000))[0]['at_s'],18)

    @skipUnless(find_spec('garmin_fit_sdk') and find_spec('fit_tool'),'需要 FIT 依赖')
    def test_cli_independent_finish(self):
        # 最后一个 record 和末圈终点都正确，只有 session 误用首圈终点。
        from garmin_fit_sdk import Encoder, Profile
        enc = Encoder()
        def send(name, **fields):
            enc.on_mesg(Profile['mesg_num'][name],fields)
        t = 1104624000
        send('FILE_ID',manufacturer='development',product=0,type='activity',time_created=t)
        send('EVENT',timestamp=t,event=0,event_type=0)
        for i in range(3):
            send('RECORD',timestamp=t+10*i,position_lat=0,position_long=i*10000,distance=90*i)
            if i:
                send('LAP',timestamp=t+10*i,start_time=t+10*(i-1),message_index=i-1,
                     total_timer_time=10,total_elapsed_time=10,total_distance=90,
                     lap_trigger=0 if i==1 else 7,end_position_lat=0,end_position_long=i*10000)
        send('EVENT',timestamp=t+20,event=0,event_type=4)
        send('SESSION',num_laps=2,start_time=t,timestamp=t+20,total_timer_time=20,
             total_elapsed_time=20,total_distance=180,end_position_lat=0,end_position_long=10000)
        send('ACTIVITY',timestamp=t+20,num_sessions=1,total_timer_time=20)
        with TemporaryDirectory() as folder:
            path = Path(folder)/'private.fit'
            path.write_bytes(enc.close())
            path.with_suffix('.gpx').write_text('<gpx><trk><trkseg><trkpt lat="0" lon="0"/>'
                f'<trkpt lat="0" lon="{20000*180/2**31}"/></trkseg></trk></gpx>')
            report = path.with_suffix('.html')
            result = subprocess.run([sys.executable,'-m','tools.activity_fit',str(path),
                                     '--markers',str(path.with_suffix('.gpx'))],capture_output=True,text=True)
            self.assertEqual(result.returncode,1)
            self.assertTrue(json.loads(result.stdout)['ends_ok'])
            self.assertIn('活动摘要终点',result.stderr)
            page = subprocess.run([sys.executable,'-m','tools.lap_report',str(path),
                                   '--markers','--html',str(report)],capture_output=True)
            self.assertEqual(page.returncode,1)
            self.assertNotIn('private.fit',report.read_text())
            self.assertIn('活动摘要终点',report.read_text())

    def test_crossed_replay(self):
        trials = json.loads(Path('docs/measurements/laps/results.json').read_text())['trials']
        self.assertEqual(set(trials),{'a-map','a-control','b-map','b-control'})
        self.assertEqual(len({r['decoded']['sha256'] for r in trials.values()}),4)
        for name,row in trials.items():
            expected = schedule(name,row['commands_ms'])
            first = 7 if name in ('a-map','b-control') else 17
            self.assertEqual(row['indices']['session'],first)
            self.assertEqual(row['indices']['laps'][0],first)
            self.assertEqual(row['lap_positions']['matching_laps'],[1])
            self.assertGreater(row['finish']['lap_to_session_m'],160)
            self.assertEqual(row['matched'],row['timer_gps'])
            self.assertEqual(len(row['operations']['matched']),len(expected))
            self.assertTrue(row['issues'])
