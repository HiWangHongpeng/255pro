from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools.outdoor import audit, review
from tools.power import COLUMNS


class Outdoor(unittest.TestCase):
    def setUp(self):
        self.row = dict(zip(COLUMNS,map(str,['a','device','19.18','settings','route','long',
                                           36000,30000,100,24,50,20,'dry'])))
        self.fit = dict(source=dict(issues=[],software_versions=[19.18]),
                        timer_s=36000,timer_window_s=36000,distance_m=50000,
                        ends_ok=True,over_5s=0,hr_samples=35000,manual_laps=1,
                        distance_laps=48,pauses=1,timeline=dict(issues=[],actions=[]),
                        lap_check=dict(count_ok=True,ordered=True,timer_s_ok=True,distance_m_ok=True),
                        sensors={'heart_rate':dict(missing_records=0,over_5s=0)})

    def test_optional_course_uses_active_fixes(self):
        from types import SimpleNamespace
        from tools.gap_report import course_section
        route = [0,.001,.002,.003,.004,.005,.004,.005]
        parked = route[:-2]+[.005]*2

        def inspect(*args,capture,**kwargs):
            active = [SimpleNamespace(position_lat=0,position_long=x,timestamp=5000+i*1000)
                      for i,x in enumerate(parked)]
            capture(active,[(5000,12000)])
            return dict(self.fit)

        with tempfile.TemporaryDirectory() as folder, patch('tools.outdoor.inspect',side_effect=inspect):
            root = Path(folder)
            (root/'a.fit').write_bytes(b'fixture')
            path = root/'a.course.gpx'
            path.write_text('<gpx><trk><trkseg>'+''.join(f'<trkpt lat="0" lon="{x}"/>' for x in route)
                            +'</trkseg></trk></gpx>')
            run = audit([self.row],root)['runs'][0]
            check = run['fit']['course']
            self.assertEqual(check['matched'][0]['at_s'],0)
            self.assertTrue(check['issues'])
            self.assertTrue(any('规划路线抽查' in msg for msg in run['review']))
            page = course_section({'<a>':run})
            self.assertIn('&lt;a&gt;',page)
            self.assertIn('按序核实',page)
            self.assertNotIn('0.005',page)
            self.assertFalse(course_section({'a':{'fit':{}}}))
            path.write_text('<gpx>')
            with self.assertRaisesRegex(ValueError,'a 规划路线核查失败'):
                audit([self.row],root)

    def test_branch_review_with_local_course(self):
        from types import SimpleNamespace
        from tools.gap_report import course_section
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root/'a.fit').write_bytes(b'fixture')
            coords = [(0,0),(0,.004),(.0003,.004),(.0003,0)]
            p = root/'a.course.gpx'
            p.write_text('<gpx><trk><trkseg>'+''.join(
                f'<trkpt lat="{y}" lon="{x}"/>' for y,x in coords)+'</trkseg></trk></gpx>')

            def simulated(*args,capture,**kwargs):
                rows = [SimpleNamespace(timestamp=1000*i,position_lat=y,position_long=.001)
                        for i,y in enumerate([0,.0003,0])]
                capture(rows,[(0,2000)])
                return dict(self.fit)

            with patch('tools.outdoor.inspect',side_effect=simulated):
                run = audit([self.row],root)['runs'][0]
            data = run['fit']['course']['branches']
            self.assertEqual(len(data['jumps']),2)
            self.assertTrue(any('路线里程差' in m for m in run['review']))
            page = course_section({'a':run})
            self.assertIn('路线里程跳变 2 处',page)
            self.assertIn('沿规划路线至少约',page)
            self.assertNotIn('.0003',page)

    def test_review(self):
        self.assertEqual(review(self.row,self.fit),[])
        for key,value in [('distance_m',49999),('timer_s',35999.5),('hr_samples',0),
                          ('ends_ok',False),('over_5s',1),('manual_laps',0),('distance_laps',0),
                          ('pauses',0),('timer_window_s',35995),('distance_m',None)]:
            with self.subTest(key=key):
                self.assertTrue(review(self.row,{**self.fit,key:value}))

    def test_long_power_review(self):
        row = dict(self.row,map_s='28800',end_pct='20')
        self.assertFalse(review(row,self.fit))
        for key,value in [('map_s','28799.999'),('start_pct','99'),('end_pct','19.9')]:
            self.assertTrue(any('耗电表' in issue for issue in review({**row,key:value},self.fit)))
        fit = dict(self.fit,map_visibility=dict(issues=['地图观察告警']))
        self.assertIn('地图观察告警',review(row,fit))

    def test_record_contributions_need_review(self):
        for record in (0,127):
            source = dict(self.fit['source'],developer=dict(record=record,session=1))
            notes = review(self.row,dict(self.fit,source=source))
            self.assertEqual(any('开发者字段' in note for note in notes),bool(record))

    def test_optional_memory_table(self):
        fit = dict(self.fit,timer_segments=[dict(start_s=0,end_s=60),dict(start_s=83,end_s=36023)])
        with tempfile.TemporaryDirectory() as folder, patch('tools.outdoor.inspect',return_value=fit):
            root = Path(folder)
            (root/'a.fit').write_bytes(b'sample')
            (root/'a.ram.csv').write_text('at_s,used_bytes,samples\n70,209921,125\n')
            run = audit([self.row],root)['runs'][0]
            self.assertEqual(run['fit']['field_memory']['max_observed_bytes'],209921)
            self.assertTrue(any('205 KiB' in issue for issue in run['review']))
            with self.assertRaisesRegex(ValueError,'无字段'):
                audit([dict(self.row,mode='stock',map_s='0')],root)

    def test_repeat_review(self):
        for delta in (None,0,0.01,25):
            fit = dict(self.fit,repeated_positions=[dict(recorded_delta_m=delta)])
            self.assertEqual(bool(review(self.row,fit)),bool(delta))

    def test_finish_comparison(self):
        for key in ('lap_to_marker_m','session_to_marker_m'):
            for delta in (None,0,30,30.01):
                fit = dict(self.fit,finish={key:delta})
                self.assertEqual(bool(review(self.row,fit)),delta==30.01)
        self.assertTrue(review(self.row,dict(self.fit,ends_ok=False,
                        finish=dict(lap_to_marker_m=0,session_to_marker_m=0))))

    def test_invalid_timer_names_the_activity(self):
        from tools.activity_fit import TimerSequenceError
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root/'bad_timer.fit').write_bytes(b'sample')
            with patch('tools.outdoor.inspect',side_effect=TimerSequenceError('事件顺序异常')):
                with self.assertRaisesRegex(TimerSequenceError,'bad_timer .*--timer-events'):
                    audit([dict(self.row,run_id='bad_timer')],root)

    def test_duplicate_activity(self):
        with tempfile.TemporaryDirectory() as folder, patch('tools.outdoor.inspect',return_value=self.fit):
            root = Path(folder)
            for name in ('a.fit','b.fit'):
                (root/name).write_bytes(b'fixture')
            result = audit([self.row],root)
            self.assertTrue(result['power']['long_runs'][0]['timer_10h'])
            with self.assertRaisesRegex(ValueError,'同一个'):
                audit([self.row,{**self.row,'run_id':'b'}],root)
            with self.assertRaisesRegex(ValueError,'活动编号'):
                audit([{**self.row,'run_id':'../a'}],root)

    def test_prefix(self):
        from tools.activity_fit import prefix_coverage
        windows = [(5000,9000),(13000,25000)]
        times = [6000,8000,11000,16000,24000]
        stats = prefix_coverage(times,windows,15)
        self.assertEqual(stats['timer_window_s'],11)
        self.assertEqual(stats['timer_gps'],3)
        self.assertEqual(stats['gaps_ms'],{1000:1,2000:1,4000:2})
        self.assertEqual(prefix_coverage(times,windows,6)['timer_window_s'],4)
        for bad in (0,21):
            with self.assertRaises(ValueError):
                prefix_coverage(times,windows,bad)

    def test_after_coverage(self):
        from tools.activity_fit import after_coverage
        windows = [(5000,9000),(13000,25000)]
        times = [6000,8000,11000,16000,24000]
        stats = after_coverage(times,windows,3)
        self.assertEqual(stats['timer_window_s'],13)
        self.assertEqual(stats['timer_gps'],3)
        self.assertEqual(stats['max_gap_s'],8)
        self.assertEqual(stats['over_5s'],1)
        for offset in (4,6,8):
            resumed = after_coverage(times,windows,offset)
            self.assertEqual(resumed['timer_window_s'],12)
            self.assertEqual(resumed['timer_gps'],2)
        self.assertEqual(after_coverage([],windows,10)['max_gap_s'],10)
        for offset in (-1,20,30):
            with self.assertRaises(ValueError):
                after_coverage(times,windows,offset)

    def test_heart_review(self):
        for key in ('over_5s','missing_records'):
            self.fit['sensors']['heart_rate'][key] = 1
            self.assertTrue(any('心率' in msg for msg in review(self.row,self.fit)))
            self.fit['sensors']['heart_rate'][key] = 0

    def test_observed_actions(self):
        self.fit['elapsed_s'] = 36010
        self.fit['timeline']['actions'] = [dict(kind='pause',at_s=120),dict(kind='resume',at_s=130),
                                           dict(kind='stop',at_s=36010)]
        with tempfile.TemporaryDirectory() as folder, patch('tools.outdoor.inspect',return_value=self.fit):
            root = Path(folder)
            (root/'a.fit').write_bytes(b'fixture')
            path = root/'a.events.csv'
            path.write_text('kind,at_s\nmanual,100\npause,120\nresume,130\nstop,36010\n')
            run = audit([self.row],root)['runs'][0]
            self.assertEqual(run['fit']['action_check']['missing'],[dict(kind='manual',observed_s=100)])
            self.assertTrue(run['review'])
            path.write_text('kind,at_s\npause,120\nresume,130\nstop,36010\n')
            ok = audit([self.row],root)['runs'][0]
            self.assertFalse(ok['review'])
            self.assertEqual(ok['fit']['clock_check']['pause_deltas_s'], [0])
            path.write_text('kind,at_s\npause,118\nresume,132\nstop,36010\n')
            errors = audit([self.row],root)['runs'][0]['review']
            self.assertEqual(len(errors), 2)
            self.assertTrue(all('clock_check' in e for e in errors))
            self.fit['timeline']['issues'].append('分圈异常')
            self.assertIn('分圈异常',review(self.row,self.fit))

    def test_source_required(self):
        self.assertTrue(review({**self.row,'firmware':'19.20'},self.fit))
        self.fit['source']['issues'] = ['来源冲突']
        self.assertIn('来源冲突',review(self.row,self.fit))
        del self.fit['source']
        self.assertTrue(review(self.row,self.fit))

    def test_review_position_steps(self):
        self.fit['position_steps'] = dict(jumps=[],splits=[dict(status='missing')])
        self.assertFalse(review(self.row,self.fit))
        self.fit['position_steps'] = dict(jumps=[{}],splits=[dict(status='jump')])
        self.assertEqual(len(review(self.row,self.fit)),2)

    def test_review_recording_seconds(self):
        seconds = dict(missing_record_s=0,recorded_without_position_s=0)
        self.fit['recording_seconds'] = seconds
        self.assertEqual(review(self.row,self.fit),[])
        for key in seconds:
            seconds[key] = 1
            self.assertEqual(len(review(self.row,self.fit)),1)
            seconds[key] = 0

    def test_observation_link(self):
        with tempfile.TemporaryDirectory() as folder, patch('tools.outdoor.inspect',return_value=self.fit) as check:
            root = Path(folder)
            (root/'a.fit').write_bytes(b'fixture')
            (root/'b.fit').write_bytes(b'another')
            lost = dict(kind='lost',run_id='a',start_s='68',end_s='78',new_alerts='0',
                        alert_s='',return_s='',clear_s='')
            normal = dict(lost,kind='normal',start_s='0',end_s='68')
            rows = [self.row,{**self.row,'run_id':'b'}]
            audit(rows,root,[normal,lost])
            self.assertEqual([c.kwargs['losses'] for c in check.call_args_list],[[(68,78)],[]])
            check.side_effect = lambda *a,**kw:dict(self.fit)
            result = audit(rows,root,[dict(lost,vibration_setting='on',vibrations='1',first_vibration_s='70')])
            self.assertTrue(any('振动' in s for s in result['runs'][0]['review']))
            self.assertNotIn('vibration',result['runs'][1]['fit'])
            for invalid in ([dict(lost,run_id='other')],[lost,lost],[]):
                with self.assertRaises(ValueError):
                    audit(rows,root,invalid)
