from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from tools.activity_fit import inspect, sensor_coverage, timed_records
from tools.compare_heart import activity, align, compare, validate_source
from tools.heart_replay import pulse, write_fixture


def record(t,hr=120,cadence=80,lon=None):
    return SimpleNamespace(timestamp=t,heart_rate=hr,cadence=cadence,
                           position_lat=0,position_long=lon)


class Sensors(unittest.TestCase):
    def test_pause_and_missing_location(self):
        windows = [(1000,4000),(9000,17000)]
        records = [record(0),record(1000),record(2000,None),record(3000,0),
                   record(5500),record(9000),record(16000,130,None)]
        stats = sensor_coverage(records,windows)
        self.assertEqual(stats['timer_records'],5)
        self.assertEqual(stats['heart_rate'],dict(samples=3,missing_records=2,
                                                  max_gap_s=7,over_5s=1))
        self.assertEqual(stats['cadence']['samples'],4)
        self.assertEqual(stats['cadence']['max_gap_s'],8)
        for bad in ([record(None)],[record(1000),record(999)]):
            with self.assertRaises(ValueError):
                list(timed_records(bad,windows))

    def test_only_heart_sample_during_pause(self):
        stats = sensor_coverage([record(5000)],[(0,4000),(6000,11000)])
        self.assertEqual(stats['heart_rate']['samples'],0)
        self.assertEqual(stats['heart_rate']['max_gap_s'],9)

    def test_offset_not_selected_by_heart(self):
        source = [record(i*1000,100+i,lon=i/20000) for i in range(6)]
        saved = [record(1000,102,lon=2/20000),record(2000,102,lon=3/20000),
                 record(3000,None,lon=4/20000),record(4000,104)]
        stats = align(source,0,saved)
        self.assertEqual(stats['offsets_s'],{1:3})
        self.assertEqual(stats['no_position_match'],1)
        self.assertEqual(stats['by_position']['heart_rate']['missing'],1)
        self.assertEqual(stats['by_position']['heart_rate']['exact'],1)
        self.assertEqual(stats['by_time']['heart_rate']['exact'],2)
        self.assertEqual(stats['by_position']['heart_rate']['mae'],.5)

    def test_ambiguous_or_out_of_window(self):
        source = [record(i*1000,lon=0) for i in range(5)]+[record(5000,lon=.1)]
        saved = [record(0,lon=0),record(0,lon=.1)]
        stats = align(source,0,saved)
        self.assertEqual(stats['no_position_match'],2)
        self.assertIsNone(stats['by_position']['heart_rate']['max_error'])

    @unittest.skipUnless(find_spec('fit_tool'),'需要 fit-tool==0.10.0')
    def test_fixture_round_trip(self):
        with TemporaryDirectory() as tmp:
            src = Path(tmp)/'test.fit'
            points = [(114+i/20000,22,100) for i in range(401)]
            write_fixture(points,src)
            stats = inspect(src,after=20)
            self.assertEqual(stats['hr_samples'],401)
            self.assertEqual(stats['after']['sensors']['heart_rate']['samples'],381)
            start,records = activity(src)
            validate_source(start,records)
            self.assertEqual([r.heart_rate for r in records],[pulse(i) for i in range(401)])
            self.assertEqual(max(r.heart_rate for r in records),160)
            with self.assertRaises(ValueError):
                compare(src,src)
            records[20].heart_rate = 0
            with self.assertRaises(ValueError):
                validate_source(start,records)
            bad = bytearray(src.read_bytes())
            bad[75] ^= 1
            src.write_bytes(bad)
            with self.assertRaisesRegex(ValueError,'CRC'):
                inspect(src)


class LapChecks(unittest.TestCase):
    def test_precision_and_gaps(self):
        from tools.activity_fit import lap_summary
        session = SimpleNamespace(num_laps=2,total_timer_time=65.001,total_distance=500.01)
        first = SimpleNamespace(start_time=0,timestamp=60000,total_timer_time=45,total_distance=350)
        last = SimpleNamespace(start_time=60000,timestamp=80000,total_timer_time=20,total_distance=150)
        good = lap_summary([first,last],session)
        self.assertTrue(good['count_ok'] and good['ordered'])
        self.assertTrue(good['timer_s_ok'] and good['distance_m_ok'])
        self.assertFalse(lap_summary([last,first],session)['ordered'])
        self.assertFalse(lap_summary([first],session)['count_ok'])
        last.total_distance = None
        last.total_timer_time = 21
        bad = lap_summary([first,last],session)
        self.assertFalse(bad['timer_s_ok'] or bad['distance_m_ok'])
        self.assertIsNone(bad['distance_m_delta'])

    def test_ten_hour_sensor_timeline(self):
        # 仅验证大样本计时计算。两小时后暂停 30 秒，恢复后有一次心率缺失。
        windows = [(0,7200000),(7230000,36030000)]
        rows = [record(s*1000,None if 20000<=s<20010 else 120) for s in range(36031)]
        result = sensor_coverage(rows,windows)
        self.assertEqual(result['timer_records'],36002)
        self.assertEqual(result['heart_rate']['missing_records'],10)
        self.assertEqual(result['heart_rate']['over_5s'],1)
        self.assertEqual(result['heart_rate']['max_gap_s'],11)
        self.assertEqual(result['cadence']['max_gap_s'],1)


class DecoderChecks(unittest.TestCase):
    @unittest.skipUnless(find_spec('fit_tool') and find_spec('garmin_fit_sdk'),'需要可选的两套 FIT 解码器')
    def test_crosscheck(self):
        from tools.fit_crosscheck import check
        with TemporaryDirectory() as tmp:
            file = Path(tmp)/'test.fit'
            write_fixture([(114+i/20000,22,100) for i in range(401)],file)
            result = check(file)
            self.assertEqual(result['records'],401)
            self.assertEqual(result['heart_rate']['positive'],401)
            self.assertEqual(result['cadence']['positive'],401)

    def test_simulator_evidence(self):
        import json
        import csv
        base = Path(__file__).resolve().parents[1]/'docs/measurements'
        with (base/'heart-callbacks.csv').open() as stream:
            data = list(csv.DictReader(stream))
        self.assertEqual(len(data),87)
        for i,r in enumerate(data):
            self.assertEqual(int(r['heart_rate']),pulse(i))
            self.assertEqual(int(r['map_active']),1)
        saved = json.loads((base/'heart-fit.json').read_text())
        checks = json.loads((base/'heart-check.json').read_text())
        reference = checks[0]
        self.assertEqual(reference['heart_rate']['positive'],401)
        for item in saved.values():
            self.assertEqual(item['source_sha256'],reference['sha256'])
            decoded = next(c for c in checks if c['sha256']==item['activity_sha256'])
            self.assertEqual(item['records'],decoded['records'])
            self.assertEqual(item['hr_samples'],decoded['heart_rate']['positive'])
            self.assertEqual(item['alignment']['no_position_match'],0)
            self.assertEqual(item['timer_events'],4)
            self.assertEqual([lap['trigger'] for lap in item['laps']],[2,0,7])
