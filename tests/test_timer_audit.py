import json
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase, skipUnless
from unittest.mock import patch

from tools.activity_fit import timer_windows
from tools.fit_crosscheck import check, timer_details, timer_audit
from tools.step_trial import align_events


def sample():
    return [
        SimpleNamespace(name='session',start_time=1234567000,timestamp=1234628000,
                        total_elapsed_time=53.001,total_timer_time=45.002,serial_number='private'),
        SimpleNamespace(name='lap',timestamp=1234628000,lap_trigger=7,end_position_lat=12.345),
    ]


def events(*items):
    return [(1234567000+at*1000,kind) for at,kind in items]


class TimerAudit(TestCase):
    def test_repeated_stop_keeps_order_and_strict_failure(self):
        raw = events((0,0),(36,4),(44,0),(53,4),(61,4))
        with patch('tools.fit_crosscheck.decode_checked',return_value=('hash',sample(),raw,{})):
            audit = timer_audit('file')
            with self.assertRaisesRegex(ValueError,'不成对'):
                check('file')
        self.assertEqual([r['event_type'] for r in audit['events']],[0,4,0,4,4])
        self.assertEqual([r['at_s'] for r in audit['events']],[0,36,44,53,61])
        self.assertIn('连续停止',audit['issues'][1])
        self.assertEqual(audit['laps'],[dict(at_s=61,trigger=7)])
        self.assertEqual(audit['elapsed_s'],53.001)
        output = json.dumps(audit)
        for value in ('private','1234567','12.345'):
            self.assertNotIn(value,output)

    def test_missing_time_or_start(self):
        for raw in ([],[(None,0),(12000,4)],events((0,4),(1,0)),events((3,0),(2,4))):
            with self.subTest(raw=raw):
                with self.assertRaises(ValueError):
                    timer_windows(raw)
                self.assertTrue(timer_details(sample(),raw)['issues'])

    def test_valid_event_types_and_same_second_restart(self):
        raw = events((0,0),(10,1),(10,0),(61,4))
        details = timer_details(sample(),raw)
        self.assertEqual(details['issues'],[])
        self.assertEqual(details['session_end_s'],61)

    def test_parse_failure_not_downgraded(self):
        with patch('tools.fit_crosscheck.decode_checked',side_effect=ValueError('CRC')):
            with self.assertRaisesRegex(ValueError,'CRC'):
                timer_audit('file')

    def test_multiple_or_reversed_signals_not_matched(self):
        raw = events((0,0),(23,4),(25,0),(32,4),(61,4))
        rows = [dict(at_s=t,kind=k) for t,k in [(24,'pause'),(32,'resume'),(61,'stop')]]
        paired = align_events(rows,timer_details(sample(),raw)['events'])
        self.assertEqual([r['matched'] for r in paired['requests']],[False,False,True])
        self.assertEqual(paired['unmatched_event_indices'],[1,2,3])

    @skipUnless(find_spec('fit_tool') and find_spec('garmin_fit_sdk'),'需要两套 FIT 依赖')
    def test_integrity_and_timer_pairing_are_independent(self):
        from garmin_fit_sdk import Encoder, Profile
        from tools.activity_fit import TimerSequenceError, inspect
        encoder = Encoder()
        t = 1104624000

        def send(kind,**fields):
            encoder.on_mesg(Profile['mesg_num'][kind],fields)

        send('FILE_ID',manufacturer='development',product=0,type='activity',time_created=t)
        send('EVENT',timestamp=t,event=0,event_type=0)
        send('RECORD',timestamp=t,position_lat=0,position_long=0,distance=0)
        for at in (53,61):
            send('EVENT',timestamp=t+at,event=0,event_type=4)
        summary = dict(timestamp=t+61,start_time=t,total_timer_time=53,total_elapsed_time=53)
        send('LAP',message_index=0,lap_trigger=7,**summary)
        send('SESSION',num_laps=1,**summary)
        send('ACTIVITY',timestamp=t+61,num_sessions=1,total_timer_time=53)
        with TemporaryDirectory() as folder:
            path = Path(folder)/'sample.fit'
            data = bytes(encoder.close())
            path.write_bytes(data)
            audit = timer_audit(path)
            self.assertEqual([e['at_s'] for e in audit['events']],[0,53,61])
            self.assertTrue(audit['timing_agrees'] and audit['issues'])
            for method in (inspect,check):
                with self.assertRaises(TimerSequenceError):
                    method(path)
            self.assertEqual(path.read_bytes(),data)
            path.write_bytes(data[:-1]+bytes([data[-1]^1]))
            with self.assertRaisesRegex(ValueError,'完整性|CRC'):
                timer_audit(path)
