import json
from importlib.util import find_spec
from tempfile import TemporaryDirectory
from pathlib import Path
from types import SimpleNamespace as Message
from unittest import TestCase, skipUnless

from tools.activity_fit import finish_summary
from tools.finish_trial import FINISH_SHA, PLAN, command_times, verify_input
from tools.fit_crosscheck import check_timing


class Finish(TestCase):
    def setUp(self):
        self.active = [Message(position_lat=0,position_long=0,distance=0),
                       Message(position_lat=None,position_long=None,distance=9)]
        self.session = Message(end_position_lat=0,end_position_long=.001,
                               timestamp=14000,total_distance=11)
        self.last = Message(end_position_lat=0,end_position_long=0,timestamp=13000)

    def test_summary_does_not_replace_fix(self):
        result = finish_summary(self.active,[self.session,self.last],self.session,11000,(0,0))
        self.assertEqual(result['lap_minus_stop_s'],2)
        self.assertEqual(result['session_minus_stop_s'],3)
        self.assertEqual(result['first_lap_to_session_m'],0)
        self.assertEqual(result['distance_after_fix_m'],11)
        self.assertEqual(result['record_to_lap_m'],0)
        self.assertEqual(result['lap_to_marker_m'],0)
        self.assertGreater(result['session_to_marker_m'],111)
        self.assertEqual(result['record_to_session_m'],result['lap_to_session_m'])

    def test_missing_and_invalid(self):
        self.session.total_distance = None
        self.session.end_position_lat = None
        self.session.timestamp = None
        result = finish_summary(self.active,[],self.session,14000)
        self.assertTrue(all(value is None for value in result.values()))
        self.session.end_position_lat = 91
        with self.assertRaisesRegex(ValueError,'越界'):
            finish_summary(self.active,[],self.session,14000)

    def test_decoder_agreement(self):
        for kind in ('lap','session'):
            raw = dict(start_position_lat=2**28,start_position_long=-2**29,
                       end_position_lat=2**29,end_position_long=-2**30)
            msg = Message(name=kind,timestamp=None,end_position_lat=45,end_position_long=-90,
                          start_position_lat=22.5,start_position_long=-45,
                          start_time=None,lap_trigger=None,message_index=None,
                          total_elapsed_time=None,total_timer_time=None,total_distance=None)
            check_timing({kind+'_mesgs':[raw]},[msg])
            for field in raw:
                with self.assertRaisesRegex(ValueError,field):
                    check_timing({kind+'_mesgs':[{**raw,field:0}]},[msg])

    @skipUnless(find_spec('fit_tool') and find_spec('garmin_fit_sdk'),'需要两套 FIT 依赖')
    def test_lap_at_marker_does_not_clear_missing_tail(self):
        from garmin_fit_sdk import Encoder, Profile
        from tools.activity_fit import inspect
        from tools.fit_crosscheck import check
        encoder = Encoder()
        t = 1104624000
        def send(kind, **fields):
            encoder.on_mesg(Profile['mesg_num'][kind],fields)
        send('FILE_ID',manufacturer='development',product=0,type='activity',time_created=t)
        send('EVENT',timestamp=t,event=0,event_type=0)
        send('RECORD',timestamp=t,position_lat=0,position_long=0,distance=0)
        send('EVENT',timestamp=t+20,event=0,event_type=4)
        summary = dict(timestamp=t+20,start_time=t,total_timer_time=20,total_elapsed_time=20,
                       total_distance=111,end_position_lat=0,end_position_long=round(.001*2**31/180))
        send('LAP',message_index=0,lap_trigger=7,**summary)
        send('SESSION',num_laps=1,**summary)
        send('ACTIVITY',timestamp=t+20,num_sessions=1,total_timer_time=20)
        with TemporaryDirectory() as folder:
            path = Path(folder)/'end.fit'
            path.write_bytes(encoder.close())
            marker = path.with_suffix('.gpx')
            marker.write_text('<gpx><trk><trkseg><trkpt lat="0" lon="0"/>'
                              '<trkpt lat="0" lon="0.001"/></trkseg></trk></gpx>')
            self.assertTrue(check(path)['timing_agrees'])
            row = inspect(path,markers=marker)
            self.assertFalse(row['ends_ok'])
            self.assertEqual(row['gap_context']['edges']['tail_timer_s'],20)
            self.assertGreater(row['last_m'],110)
            self.assertLess(row['finish']['lap_to_marker_m'],.02)
            self.assertLess(row['finish']['session_to_marker_m'],.02)
            self.assertEqual(row['finish']['distance_after_fix_m'],111)

    def test_bad_commands(self):
        data = dict(start=0,play=250,lap=9250,stop=21500,save=21750)
        self.assertEqual(command_times(data,21500,True),250)
        for bad in [[],{},dict(data,start=False),dict(data,save=21500),
                    dict(data,play=451),dict(data,lap=None)]:
            with self.assertRaises(ValueError):
                command_times(bad,21500,True)

    def test_unmatched_first(self):
        row = dict(positions=2,indices={'first':30})
        data = dict(matched=1,fixes=[(0,None),(2,2)])
        verify_input(row,data,reused=True)
        self.assertEqual(row['unmatched_s'],[0])
        with self.assertRaises(ValueError):
            verify_input(row,data,reused=False)
        with self.assertRaises(ValueError):
            verify_input(row,dict(data,fixes=[(0,0),(2,None)]),reused=True)
        row['indices']['first']=1
        with self.assertRaises(ValueError):
            verify_input(row,data,reused=True)

    def test_previous(self):
        root = Path('docs/measurements')
        previous = json.loads((root/'finish-previous.json').read_text())
        source = json.loads((root/'coexist.json').read_text())
        self.assertEqual(len(previous),8)
        for key,row in previous.items():
            name,field = key.split('-')
            self.assertEqual(row['sha256'],source['trials'][name][field]['decoded']['sha256'])
            if name=='continuous':
                self.assertEqual(row['finish']['lap_to_session_m'],0)
                self.assertIsNone(row['finish']['first_lap_to_session_m'])
            else:
                self.assertEqual(row['finish']['first_lap_to_session_m'],0)
                self.assertGreater(row['finish']['lap_to_session_m'],280)
        for name,index in [('interrupted',103),('repeat',102)]:
            self.assertEqual(previous[name+'-map']['indices']['record'],98)
            self.assertEqual(previous[name+'-control']['indices']['record'],index)
            for field in ('map','control'):
                self.assertEqual(previous[name+'-'+field]['indices']['lap'],index)

    def test_paired_archive(self):
        from tools.finish_trial import group_stats
        root = Path('docs/measurements')
        archive = json.loads((root/'finish.json').read_text())
        reference = json.loads((root/'coexist.json').read_text())
        old = json.loads((root/'finish-previous.json').read_text())
        hashes = {r['sha256'] for r in old.values()}
        for key in ('archive','map_sha256','control_sha256'):
            self.assertEqual(archive[key],reference[key])
        self.assertEqual(archive['gpx'],FINISH_SHA)
        trials = archive['trials']
        self.assertEqual(set(trials),set(PLAN)|{'cold/b','cold/c','cold/d'})
        self.assertEqual(archive['groups'],group_stats(trials))
        unmatched = set()
        for name,pair in trials.items():
            stop,fast = PLAN[name.split('/')[-1]]
            self.assertEqual(set(pair),{'map','control'})
            for field,r in pair.items():
                hashes.add(r['sha256'])
                delay = command_times(r['commands_ms'],stop,fast==field)
                self.assertEqual(delay,r['save_delay_ms'])
                self.assertEqual(len(r['unmatched_s']),r['positions']-r['matched'])
                points = r['indices']
                if r['unmatched_s']:
                    self.assertEqual(r['unmatched_s'],[0])
                    self.assertEqual(points['first'],30)
                    unmatched.add(name+'-'+field)
                self.assertEqual(points['lap_start'],points['session_start'])
                if name=='cold/d' and field=='control':
                    # 第一个逐点定位在第 2 秒，摘要使用此前的起点。
                    self.assertEqual((points['first'],points['lap_start'],r['edges']['head_timer_s']),(1,0,2))
                else:
                    self.assertEqual(points['first'],points['lap_start'])
                self.assertEqual(r['finish']['first_lap_to_session_m'],0)
                delta = r['finish']['lap_minus_stop_s']
                self.assertEqual(delta,r['finish']['session_minus_stop_s'])
                self.assertEqual(abs(delta)>1,'最后一圈与停止计时不一致' in r['issues'])
                self.assertEqual(r['edges']['tail_timer_s'],r['actions']['stop'][0]-r['edges']['last_s'])
        self.assertEqual(unmatched,{'b-control','c-map','d-control'})
        self.assertEqual(len(hashes),22)
        control = trials['cold/b']['control']
        self.assertEqual(control['edges']['tail_timer_s'],6)
        self.assertEqual(control['finish']['record_to_lap_m'],18.37)
